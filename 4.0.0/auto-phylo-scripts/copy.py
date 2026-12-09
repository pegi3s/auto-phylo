#!/usr/bin/env python3
import glob
import os
import re
import shutil
import sys

copy_autop_version = "4.0.0"


def main():
    input_dir, out_dir, prefix = sys.argv[1], sys.argv[2], sys.argv[3]

    out_path = f"/data/{out_dir}"
    step1_dir = f"/data/{prefix}1-Copying_files"
    os.makedirs(out_path, exist_ok=True)
    os.makedirs(step1_dir, exist_ok=True)

    for f in glob.glob(f"/data/{input_dir}/*"):
        if os.path.isfile(f):
            shutil.copy(f, step1_dir)
    for f in glob.glob(f"{step1_dir}/*"):
        shutil.copy(f, out_path)

    versions_file = "/data/files_to_keep/versions.csv"
    with open(versions_file) as f:
        versions_content = f.read()
    if not re.search(r"^\s*copy\s", versions_content, re.MULTILINE):
        with open(versions_file, "a") as f:
            f.write(f"copy {copy_autop_version},,,\n")


if __name__ == "__main__":
    print("Copying files", flush=True)
    main()
