#!/usr/bin/env python3
import glob
import os
import re
import shutil
import subprocess
import sys

TreeTime_autop_version = "4.0.0"
TreeTime_docker_version = "0.12.1"
TreeTime_program_version = "0.12.1"
treetime_ref = "Sagulenko, P., Puller, V., & Neher, R. A. (2018)"
treetime_doi = "10.1093/ve/vex042"


def read_config(*names):
    """Source /data/config with bash and return the requested variables."""
    script = "set -e\n. /data/config\n" + "\n".join(f'printf \'%s\\n\' "${name}"' for name in names)
    output = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout
    return dict(zip(names, output.split("\n")))


def main():
    global TreeTime_autop_version, TreeTime_docker_version, TreeTime_program_version
    global treetime_ref, treetime_doi

    input_dir, out_dir, prefix = sys.argv[1], sys.argv[2], sys.argv[3]

    config = read_config("dir", "project", "treetime_docker_c_version")
    data_dir = config["dir"]
    project = config["project"]

    if config["treetime_docker_c_version"]:
        TreeTime_autop_version = "?"
        TreeTime_docker_version = config["treetime_docker_c_version"]
        TreeTime_program_version = "?"
        treetime_ref = "?"
        treetime_doi = "?"

    alignment_file = glob.glob(f"/data/{input_dir}/*.nuc_aligned")[0]
    tree_file = glob.glob(f"/data/{input_dir}/*.nwk")[0]

    step1_dir = f"/data/{prefix}1-TreeTime_ancestral_reconstruction"
    os.makedirs(step1_dir, exist_ok=True)
    subprocess.run(["docker", "run", "--rm", "-v", f"{data_dir}:/data",
                    f"pegi3s/treetime:{TreeTime_docker_version}",
                    "ancestral", "--aln", alignment_file, "--tree", tree_file, "--outdir", step1_dir],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    os.makedirs(f"/data/{out_dir}", exist_ok=True)
    for f in glob.glob(f"{step1_dir}/*ancestral_sequences*"):
        shutil.copy(f, f"/data/{out_dir}")

    versions_file = "/data/files_to_keep/versions.csv"
    with open(versions_file) as f:
        versions_content = f.read()
    if not re.search(r"^\s*TreeTime", versions_content, re.MULTILINE):
        with open(versions_file, "a") as f:
            f.write(f'TreeTime {TreeTime_autop_version},pegi3s/treetime:{TreeTime_docker_version},'
                     f'TreeTime {TreeTime_program_version},"{treetime_ref}","{treetime_doi}"\n')

    refs_file = f"/data/{project}/intermediate_files/refs/tmp_references"
    with open(refs_file, "a") as f:
        f.write(f'treetime_ref="{treetime_ref}"\ntreetime_doi="{treetime_doi}"\n')


if __name__ == "__main__":
    print("Reconstructing ancestral sequences with TreeTime", flush=True)
    main()
