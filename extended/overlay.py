#!/usr/bin/env python3
"""Lock, verify and fetch the Jazzy overlay. Never mutate an existing checkout."""
import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import yaml

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "jazzy.repos"
TABLE = HERE / "dependencies.tsv"
ROOTS = """gz_sim_vendor gz_launch_vendor ros_gz ros_gz_bridge gz_ros2_control navigation2 nav2_bringup
slam_toolbox moveit ros2_control ros2_controllers cv_bridge image_pipeline pcl_ros
serial_driver joy usb_cam""".split()
CONTEXT = dict(ROS_VERSION="2", ROS_PYTHON_VERSION="3", ROS_DISTRO="jazzy",
               GZ_BUILD_FROM_SOURCE="")
COLUMNS = ("name", "repository", "version", "release", "core", "overlay",
           "external", "test_depend", "tag")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args, cwd=HERE, timeout=60):
    return subprocess.check_output(
        ["git", *args], text=True, cwd=cwd, timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https"},
    ).strip()


def tagged_commit(url, tags):
    # Use the commit, not the annotated tag object.
    refs = ["refs/tags/" + tag for tag in tags]
    output = git("ls-remote", "--tags", url, *refs, *(r + "^{}" for r in refs))
    found = {ref: sha for sha, ref in (line.split() for line in output.splitlines())}
    for tag, ref in zip(tags, refs):
        if ref in found:
            return tag, found.get(ref + "^{}", found[ref])
    raise ValueError(f"No release tag {tags} at {url}")


def normalize(url):
    return url.removesuffix(".git").lower()


def core_urls(path):
    data = yaml.safe_load(path.read_text())["repositories"]
    return {normalize(item["url"]) for item in data.values()}


def parallel(function, names):
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(names, pool.map(function, names)))


def refresh(cache_path, core, collection):
    from catkin_pkg.condition import evaluate_condition

    raw = cache_path.read_bytes()
    cache = yaml.safe_load(gzip.decompress(raw))
    require(cache["name"] == "jazzy", "Expected a Jazzy distribution cache")
    repos = cache["distribution_file"][0]["repositories"]
    xmls = cache["release_package_xmls"]
    base = {name for name, info in repos.items()
            if normalize(info.get("source", {}).get("url", "")) in core}
    require(len(base) == len(core), "Core manifest differs from rosdistro source URLs")
    members = {n: r["release"].get("packages", [n])
               for n, r in repos.items() if "release" in r}
    owner = {pkg: repo for repo, pkg_names in members.items() for pkg in pkg_names}
    require(set(ROOTS) <= owner.keys(), "Missing root release")
    pending = set(ROOTS)
    chosen = set()
    records = {}
    while pending:
        name = pending.pop()
        repo = owner[name]
        if repo in chosen:
            continue
        chosen.add(repo)
        release = repos[repo]["release"]
        # Include *all* released siblings in each repo. colcon discovers them together.
        for pkg in members[repo]:
            root = ET.fromstring(xmls[pkg])
            require(root.findtext("name") == pkg, f"Unexpected manifest for {pkg}")
            deps = {"core": set(), "overlay": set(), "external": set(), "test_depend": set()}
            for element in root:
                if not element.tag.endswith("depend"):
                    continue
                if not evaluate_condition(element.get("condition"), CONTEXT):
                    continue
                dependency = element.text.strip()
                if dependency not in owner:
                    scope = "external"
                elif owner[dependency] in base:
                    scope = "core"
                else:
                    scope = "overlay"
                    pending.add(dependency)
                deps[scope].add(dependency)
                if element.tag == "test_depend":
                    deps["test_depend"].add(dependency)
            records[pkg] = dict(name=pkg, repository=repo, version=root.findtext("version"),
                                release=release["version"],
                                **{k: " ".join(sorted(v)) for k, v in deps.items()})

    def resolve(name):
        repo = repos[name]
        # OMPL is indexed as doc + release, without a separate source stanza.
        source = repo.get("source") or repo["doc"]
        url = source["url"]
        version = repo["release"]["version"].rsplit("-", 1)[0]
        tag, sha = tagged_commit(url, [version, "v" + version])
        return dict(type="git", url=url, version=sha), tag

    # Build Gazebo libraries directly in their own workspace too. ament_vendor
    # disables nested external project tests, so ROS vendor tests alone are insufficient.
    collection_raw = collection.read_bytes()
    harmonic = yaml.safe_load(collection_raw)["repositories"]

    def resolve_gz(repo):
        vendor = repo.replace("-", "_") + "_vendor"
        desc = ET.fromstring(xmls[vendor]).findtext("description")
        version = re.search(r"\b(\d+\.\d+\.\d+)\b", desc).group(1)
        major = version.split(".")[0]
        url = normalize(harmonic[repo]["url"]) + ".git"
        require(url == f"https://github.com/gazebosim/{repo}.git", f"Unexpected URL for {repo}")
        require(harmonic[repo]["version"] == ("sdf" if repo == "sdformat" else repo) + major,
                f"Unexpected Harmonic major for {repo}")
        tag, commit = tagged_commit(url, [f"{repo}{major}_{version}"])
        return dict(type="git", url=url, version=commit), tag, vendor

    gazebo = parallel(resolve_gz, sorted(harmonic))
    resolved = parallel(resolve, sorted(chosen))
    header = f"# Jazzy distribution cache sha256 {hashlib.sha256(raw).hexdigest()}\n"
    provenance = f"# Harmonic collection sha256 {hashlib.sha256(collection_raw).hexdigest()}\n"
    gz = {key: value[0] for key, value in gazebo.items()}
    (HERE / "harmonic.repos").write_text(
        header + provenance + yaml.safe_dump({"repositories": gz}, sort_keys=False))
    with (HERE / "harmonic.tsv").open("w", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(["repository", "tag", "vendor"])
        for name, (_, tag, vendor) in gazebo.items():
            writer.writerow([name, tag, vendor])
    locked = {key: value[0] for key, value in resolved.items()}
    MANIFEST.write_text(header + yaml.safe_dump({"repositories": locked}, sort_keys=False))
    with TABLE.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for name, row in sorted(records.items()):
            writer.writerow(dict(row, tag=resolved[row["repository"]][1]))


def load(core, harmonic):
    with TABLE.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    locked = yaml.safe_load(MANIFEST.read_text())["repositories"]
    names = {row["name"] for row in rows}
    require(len(names) == len(rows) and set(ROOTS) <= names, "Duplicate or missing packages")
    tags = {row["repository"]: row["tag"] for row in rows}
    require(tags.keys() == locked.keys(), "Manifest and dependency table disagree")
    for row in rows:
        require(set(row["overlay"].split()) <= names, f"Missing dependency of {row['name']}")
        require(tags[row["repository"]] == row["tag"], f"Tag mismatch for {row['name']}")
    if harmonic:
        with (HERE / "harmonic.tsv").open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        locked = yaml.safe_load((HERE / "harmonic.repos").read_text())["repositories"]
        tags = {row["repository"]: row["tag"] for row in rows}
        require(len(locked) == 16 and tags.keys() == locked.keys(), "Harmonic manifest mismatch")
        # The package name in gz-fuel-tools/package.xml uses an underscore.
        names = {tag.split("_")[0].replace("fuel-tools", "fuel_tools") for tag in tags.values()}
    for name, source in locked.items():
        require(re.fullmatch(r"[A-Za-z0-9_-]+", name), f"Unsafe repository name {name}")
        require(source["type"] == "git" and re.fullmatch(r"[0-9a-f]{40}", source["version"]),
                f"Unpinned repository {name}")
        require(re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+\.git", source["url"]),
                f"Unexpected source URL for {name}")
        require(normalize(source["url"]) not in core, f"{name} overlaps core")
    if harmonic:
        print(f"{len(locked)} pinned Harmonic repositories")
    else:
        core_count = len(set().union(*(r["core"].split() for r in rows)))
        external = set().union(*(r["external"].split() for r in rows))
        print(f"{len(locked)} pinned repositories, {len(rows)} released packages, "
              f"{core_count} core dependencies, {len(external)} external keys")
    return locked, tags, names


def verify_source(src, name, source, tag, fetch):
    checkout = src / name
    require(not checkout.is_symlink(), f"Refusing symlink {checkout}")
    clone = fetch and not checkout.exists()
    if clone:
        git("clone", "--depth=1", "--single-branch", "--branch", tag,
            "--", source["url"], str(checkout), timeout=900)
    require((checkout / ".git").is_dir(), f"Missing checkout for {name}")
    require(git("remote", "get-url", "origin", cwd=checkout) == source["url"],
            f"Unexpected origin for {name}")
    require(git("rev-parse", "HEAD", cwd=checkout) == source["version"],
            f"Unexpected commit for {name}")
    require(not git("status", "--porcelain", cwd=checkout), f"Local modifications in {name}")
    if (checkout / ".gitmodules").exists():
        if clone:
            git("submodule", "update", "--init", "--recursive", "--depth", "1",
                cwd=checkout, timeout=900)
        states = subprocess.check_output(["git", "submodule", "status", "--recursive"],
                                         cwd=checkout, text=True)
        require(all(line.startswith(" ") for line in states.splitlines()),
                f"Uninitialized or mismatched submodule in {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "check", "remote", "fetch",
                                         "verify", "discovery"])
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--collection", type=Path)
    parser.add_argument("--harmonic", action="store_true")
    parser.add_argument("--core", type=Path, default=HERE.parent / "ros2.repos")
    parser.add_argument("--discovered", type=Path)
    args = parser.parse_args()
    core = core_urls(args.core)
    if args.action == "refresh":
        require(args.cache and args.collection, "Pass --cache and --collection")
        refresh(args.cache, core, args.collection)
    locked, tags, names = load(core, args.harmonic)
    src = HERE / ("harmonic/src" if args.harmonic else "src")
    require(not src.parent.is_symlink(), f"Refusing symlink {src.parent}")
    if args.action == "remote":
        def remote(name):
            source = locked[name]
            _, commit = tagged_commit(source["url"], [tags[name]])
            require(source["version"] == commit, f"Remote tag changed for {name}")
        parallel(remote, sorted(locked))
        print("All release tags match the pinned commits.")
    elif args.action in ("fetch", "verify"):
        if args.action == "fetch":
            src.mkdir(parents=True, exist_ok=True)
        require(src.is_dir() and not src.is_symlink(), f"Expected source directory {src}")
        known = set(locked) | {".DS_Store"}
        if not args.harmonic:
            # devices/fetch.sh puts its repositories beside the others.
            known |= set(yaml.safe_load((HERE / "devices/devices.repos").read_text())["repositories"])
        extra = {p.name for p in src.iterdir()} - known
        require(not extra, f"Unexpected entries in src: {sorted(extra)}")
        for name, source in locked.items():
            verify_source(src, name, source, tags[name], args.action == "fetch")
        print("Source checkout verified.")
    elif args.action == "discovery":
        require(args.discovered, "Pass --discovered PATH to colcon list --names-only output")
        found = args.discovered.read_text().splitlines()
        missing = names - set(found)
        extra = set(found) - names
        if extra:
            print(f"Additional discovered packages included in full build: {sorted(extra)}")
        require(len(found) == len(set(found)), "Duplicate package names")
        require(not missing, f"Released packages absent from discovery: {sorted(missing)}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
