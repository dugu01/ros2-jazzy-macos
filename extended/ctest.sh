# Source in Bash. run_ctest FOLDER ARGUMENTS... tests a build folder.
# With ONLY_FAILED=1 it repeats the tests that failed last time and skips folders where all passed.
run_ctest() {
  local dir=$1 last="$1/Testing/Temporary" only=()
  shift
  if [[ ${ONLY_FAILED:-0} == 1 && -f $last/LastTest.log ]]; then
    # CTest alone would run everything again where nothing failed.
    [[ -s $last/LastTestsFailed.log ]] || { echo "All passed before"; return 0; }
    only=(--rerun-failed)
  fi
  # shellcheck disable=SC2086
  ctest --test-dir "$dir" -j1 --output-on-failure ${only[@]+"${only[@]}"} "$@" ${CTEST_ARGS:-}
}
