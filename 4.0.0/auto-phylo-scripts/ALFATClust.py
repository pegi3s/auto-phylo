#!/usr/bin/env python3
import glob
import os
import re
import shutil
import subprocess
import sys

alfatclust_autop_version = "4.0.0"
alfatclust_docker_version = "20.05.2026"
alfatclust_program_version = "20.05.2026"
alfatclust_seda_docker_version = "1.7.5-docker29.0.1"
alfatclust_seda_program_version = "1.7.5"
alfatclust_ref = "Chiu, J. K. H., & Ong, R. T. H. (2022)"
alfatclust_doi = "10.1186/s12859-022-04643-9"
seda_ref = "Lopez-Fernandez, H., Duque, P., Vazquez, N., Fdez-Riverola, F., Reboiro-Jato, M., Vieira, C. P., & Vieira, J. (2022)"
seda_doi = "10.1109/TCBB.2020.3040383"


def read_config(*names):
    """Source /data/config with bash and return the requested variables."""
    script = "set -e\n. /data/config\n" + "\n".join(f'printf \'%s\\n\' "${name}"' for name in names)
    output = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout
    return dict(zip(names, output.split("\n")))


def main():
    global alfatclust_autop_version, alfatclust_docker_version, alfatclust_program_version
    global alfatclust_seda_docker_version, alfatclust_seda_program_version
    global alfatclust_ref, alfatclust_doi, seda_ref, seda_doi

    input_dir, out_dir, prefix = sys.argv[1], sys.argv[2], sys.argv[3]

    # Standardized configuration lookup including 'alfatclust_seq_type'
    config = read_config("dir", "project", "alfatclust_kmer", "alfatclust_lower_bound",
                         "alfatclust_noise_margin", "alfatclust_seq_type",
                         "alfatclust_docker_c_version", "alfatclust_seda_docker_c_version")
    data_dir = config["dir"]
    project = config["project"]

    if config["alfatclust_docker_c_version"]:
        alfatclust_autop_version = "?"
        alfatclust_docker_version = config["alfatclust_docker_c_version"]
        alfatclust_program_version = "?"
        alfatclust_ref = "?"
        alfatclust_doi = "?"

    if config["alfatclust_seda_docker_c_version"]:
        alfatclust_autop_version = "?"
        alfatclust_seda_docker_version = config["alfatclust_seda_docker_c_version"]
        alfatclust_seda_program_version = "?"
        seda_ref = "?"
        seda_doi = "?"

    # Base docker run command mounting data_dir to /data in the container
    start = ["docker", "run", "--rm", "-v", f"{data_dir}:/data",
             f"pegi3s/seda:{alfatclust_seda_docker_version}", "/opt/SEDA/run-cli.sh"]

    # Host-side filesystem operations
    file_name = os.listdir(f"/data/{input_dir}")[0]

    step1_dir_name = f"{prefix}1-ALFATClust_remove_line_breaks"
    step1_host_path = f"/data/{step1_dir_name}"
    os.makedirs(step1_host_path, exist_ok=True)
    
    # 1. Copy file to step1 output folder
    target_file = f"{step1_host_path}/{file_name}"
    shutil.copy(f"/data/{input_dir}/{file_name}", target_file)

    # 2. Replace all spaces in the input file with underscores
    with open(target_file, "r") as f:
        content = f.read()
    with open(target_file, "w") as f:
        f.write(content.replace(" ", "_"))

    # SEDA execution using container-relative paths (/data/...)
    subprocess.run(start + [
        "reformat",
        "-id", f"/data/{step1_dir_name}",
        "-od", f"/data/{step1_dir_name}",
        "-rlb"
    ], check=True)

    alfatclust_args = []
    k_mer = config["alfatclust_kmer"]
    if k_mer:
        alfatclust_args += ["-k", k_mer]
    if config["alfatclust_lower_bound"]:
        alfatclust_args += ["-l", config["alfatclust_lower_bound"]]
    if config["alfatclust_noise_margin"]:
        alfatclust_args += ["-m", config["alfatclust_noise_margin"]]
    if config["alfatclust_seq_type"]:
        alfatclust_args += ["-b", config["alfatclust_seq_type"]]

    step2_dir_name = f"{prefix}2-ALFATClust_clustering"
    step2_host_path = f"/data/{step2_dir_name}"
    os.makedirs(step2_host_path, exist_ok=True)

    # ALFATClust execution using container-relative paths (/data/...)
    container_input_file = f"/data/{step1_dir_name}/{file_name}"
    container_output_file = f"/data/{step2_dir_name}/{file_name}.cluster_information"

    subprocess.run([
        "docker", "run", "--rm", "-v", f"{data_dir}:/data",
        f"pegi3s/alfatclust:{alfatclust_docker_version}", "alfatclust",
        "-i", container_input_file,
        "-o", container_output_file
    ] + alfatclust_args, check=True)

    # Copy results to final output directory on the host
    os.makedirs(f"/data/{out_dir}", exist_ok=True)
    for f in glob.glob(f"{step2_host_path}/*cluster_information"):
        shutil.copy(f, f"/data/{out_dir}")

    # Log versioning details
    versions_file = "/data/files_to_keep/versions.csv"
    if os.path.exists(versions_file):
        with open(versions_file) as f:
            versions_content = f.read()
        if not re.search(r"^\s*ALFATClust", versions_content, re.MULTILINE):
            with open(versions_file, "a") as f:
                f.write(f'ALFATClust {alfatclust_autop_version},'
                        f'pegi3s/alfatclust:{alfatclust_docker_version},'
                        f'ALFATClust {alfatclust_program_version},"{alfatclust_ref}","{alfatclust_doi}"\n')
                f.write(f',pegi3s/seda:{alfatclust_seda_docker_version},SEDA {alfatclust_seda_program_version},'
                        f'"{seda_ref}","{seda_doi}"\n')

    # Log citation details
    refs_file = f"/data/{project}/intermediate_files/refs/tmp_references"
    if os.path.exists(os.path.dirname(refs_file)):
        with open(refs_file, "a") as f:
            f.write(f'alfatclust_ref="{alfatclust_ref}"\nalfatclust_doi="{alfatclust_doi}"\n')
            f.write(f'seda_ref="{seda_ref}"\nseda_doi="{seda_doi}"\n')


if __name__ == "__main__":
    print("Clustering sequences with ALFATClust", flush=True)
    main()
