# Licenses of the included software

The [Apache License 2.0](LICENSE) covers the files written for this project. The parts below have other authors.

`src/` contains the sources of 108 repositories at the commits in [revisions.txt](revisions.txt), with the changes in [patches](patches/series.tsv). They keep their own licenses. Read the license files and the `package.xml` of a package before you redistribute it. Most use Apache 2.0 or BSD.

These packages in `src/` name a GPL or LGPL license in their `package.xml`:

| Package | License |
| --- | --- |
| liblz4_vendor | Apache License 2.0, BSD, GPLv2 |
| orocos_kdl_vendor | Apache License 2.0, LGPL-2.1-or-later |
| python_orocos_kdl_vendor | Apache License 2.0, LGPL-2.1-or-later |
| tlsf | GNU Lesser Public License 2.1 |
| tlsf_cpp | GNU Lesser Public License 2.1, Apache License 2.0 |
| uncrustify_vendor | Apache License 2.0, GNU General Public License v2.0 |

Fourteen repositories have no license file of their own: navigation_msgs, pluginlib, ros_tutorials, yaml_cpp_vendor and ten rqt plugins (action, console, graph, msg, publisher, py_console, service_caller, shell, srv, topic). Their `package.xml` files name BSD, Apache 2.0 or MIT.

| Other parts | License |
| --- | --- |
| [macos/drivers and macos/tests](macos/) | [Apache 2.0](macos/LICENSE) |
| Changes adapted from RoboStack | [MIT, Jazzy](licenses/RoboStack-MIT.txt) and [MIT, Lyrical](licenses/RoboStack-Lyrical-MIT.txt) |
| All `.patch` files, such as those in `patches/` and `extended/` | The license of the project they change |

The scripts download more libraries, listed in `pixi.lock` and the files in `extended/`. They are not part of this repository and have their own licenses.

The private keys under `src/eProsima/Fast-DDS` are public test and example keys of that project. Never use them for a real robot.
