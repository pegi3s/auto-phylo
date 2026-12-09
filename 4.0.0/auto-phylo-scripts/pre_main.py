#!/usr/bin/env python3
import os
import shutil
import subprocess
import urllib.request
import zipfile
import re
import sys

from module_utils import resolve_module_path

pre_main_autop_version = "4.0.0"

DATA_DIR = "data" if os.path.isdir("data") else "/data"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def strip_cr(path):
    if os.path.exists(path):
        with open(path, "rb") as f:
            content = f.read()
        with open(path, "wb") as f:
            f.write(content.replace(b"\r", b""))


def clean_working_directory(base_dir=DATA_DIR):
    keep_files = {"config", "log", "pipeline", "README", "README.txt"}
    keep_dirs = {"input", "protocols"}

    print("  [CLEANUP] Removing previous result files and folders...", flush=True)
    for item in os.listdir(base_dir):
        item_path = os.path.join(base_dir, item)
        if os.path.isdir(item_path):
            if item not in keep_dirs:
                shutil.rmtree(item_path, ignore_errors=True)
        else:
            if item not in keep_files and not item.endswith('.py') and not item.endswith('.zip'):
                os.remove(item_path)


def fetch_protocol(target_name, dest_dir):
    prot_path = os.path.join(dest_dir, target_name)
    if os.path.exists(prot_path):
        return True

    zip_path = os.path.join(dest_dir, f"{target_name}.zip")
    urls_to_try = []
    urls_to_try.append(f"http://evolution6.i3s.up.pt/static/pegi3s/dockerfiles/auto-phylo_protocols/{target_name}.zip")

    if target_name.startswith("protocol_"):
        test_equiv = target_name.replace("protocol_", "test_")
        urls_to_try.append(f"http://evolution6.i3s.up.pt/static/auto-phylo/v2/test_data/{test_equiv}.zip")

    success = False
    for url in urls_to_try:
        try:
            urllib.request.urlretrieve(url, zip_path)
            success = True
            break
        except Exception:
            continue

    if not success:
        if os.path.exists(prot_path): shutil.rmtree(prot_path)
        return False

    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(prot_path)
        os.remove(zip_path)

        extracted_items = os.listdir(prot_path)
        if len(extracted_items) == 1 and os.path.isdir(os.path.join(prot_path, extracted_items[0])):
            nested_dir = os.path.join(prot_path, extracted_items[0])
            for item in os.listdir(nested_dir):
                shutil.move(os.path.join(nested_dir, item), prot_path)
            os.rmdir(nested_dir)
        return True
    except Exception as e:
        print(f"Error extracting {target_name}: {e}", flush=True)
        return False


def main():
    strip_cr(f"{DATA_DIR}/pipeline")
    strip_cr(f"{DATA_DIR}/config")

    with open(f"{DATA_DIR}/pipeline", encoding="utf-8-sig") as f:
        pipeline_lines = f.read().splitlines()
    check_pipeline = pipeline_lines[0] if pipeline_lines else ""

    if check_pipeline == "pipeline_drawing":
        print("Drawing the pipeline", flush=True)
        os.makedirs(f"{DATA_DIR}/files_to_keep", exist_ok=True)
        with open(f"{DATA_DIR}/pipeline", "w") as f:
            f.write("\n".join(pipeline_lines[1:]) + ("\n" if len(pipeline_lines) > 1 else ""))
        subprocess.run([resolve_module_path("pipeline_drawing")])
        with open(f"{DATA_DIR}/pipeline") as f:
            rest = f.read()
        with open(f"{DATA_DIR}/pipeline", "w") as f:
            f.write("pipeline_drawing\n" + rest)
        shutil.rmtree(f"{DATA_DIR}/files_to_keep")

    elif check_pipeline == "protocol_description":
        print("Please see the generated protocol description file", flush=True)
        url = "http://evolution6.i3s.up.pt/static/pegi3s/dockerfiles/auto-phylo_protocols/protocol_description"
        try:
            urllib.request.urlretrieve(url, f"{DATA_DIR}/protocol_description")
        except Exception:
            pass

    elif any(line.startswith("test ") for line in pipeline_lines):
        test_targets = [line.split(" ", 1)[1].strip() for line in pipeline_lines if line.startswith("test ")]
        print(f"=== AutoPhylo Test Mode ===", flush=True)
        print(f"Targets: {', '.join(test_targets)}\n", flush=True)

        protocols_repo_dir = f"{DATA_DIR}/protocols"
        os.makedirs(protocols_repo_dir, exist_ok=True)

        available_protocols = []
        for i in range(1, 31):
            available_protocols.append(f"protocol_{i}")
            for suffix in ['a', 'b', 'c', 'd']:
                available_protocols.append(f"protocol_{i}{suffix}")

        protocols_to_run = []
        for target in test_targets:
            if target.startswith("protocol_") or target.startswith("protcol_"):
                target = target.replace("protcol_", "protocol_")
                if target[-1].isdigit():
                    targets_to_check = [target] + [f"{target}{s}" for s in ['a', 'b', 'c', 'd']]
                    for t in targets_to_check:
                        if fetch_protocol(t, protocols_repo_dir):
                            if t not in protocols_to_run:
                                protocols_to_run.append(t)
                else:
                    if fetch_protocol(target, protocols_repo_dir):
                        if target not in protocols_to_run:
                            protocols_to_run.append(target)
            elif target == "all":
                for prot in available_protocols:
                    if fetch_protocol(prot, protocols_repo_dir):
                        if prot not in protocols_to_run:
                            protocols_to_run.append(prot)
            else:
                for prot in available_protocols:
                    if fetch_protocol(prot, protocols_repo_dir):
                        pipeline_path = os.path.join(protocols_repo_dir, prot, "pipeline")
                        if os.path.exists(pipeline_path):
                            with open(pipeline_path, "r") as p_file:
                                if target in p_file.read():
                                    if prot not in protocols_to_run:
                                        protocols_to_run.append(prot)

        if not protocols_to_run:
            print("No valid protocols found matching your criteria.", flush=True)
            return

        for prot in protocols_to_run:
            print(f"\n>>> Executing {prot} >>>", flush=True)
            clean_working_directory(DATA_DIR)
            src_dir = os.path.join(protocols_repo_dir, prot)
            for item in os.listdir(src_dir):
                s = os.path.join(src_dir, item)
                d = os.path.join(DATA_DIR, item)
                if os.path.isdir(s):
                    shutil.copytree(s, d, dirs_exist_ok=True)
                else:
                    shutil.copy2(s, d)

            strip_cr(f"{DATA_DIR}/pipeline")
            strip_cr(f"{DATA_DIR}/config")

            config_path = os.path.join(DATA_DIR, "config")
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8-sig") as c_file:
                    c_content = c_file.read()
                target_path = os.path.abspath(DATA_DIR)
                if re.search(r"^\s*dir\s*=.*", c_content, flags=re.MULTILINE):
                    c_content = re.sub(r"^\s*dir\s*=.*", f"dir={target_path}", c_content, flags=re.MULTILINE)
                else:
                    c_content += f"\n# Auto-injected directory path\ndir={target_path}\n"
                with open(config_path, "w", encoding="utf-8") as c_file:
                    c_file.write(c_content)

            check_cmd = [
                "python3",
                os.path.join(SCRIPT_DIR, "compatibility_check.py"),
                os.path.join(SCRIPT_DIR, "module_defs.conf"),
                os.path.join(SCRIPT_DIR, "compatibility_rules.json"),
                os.path.join(DATA_DIR, "pipeline")
            ]
            comp_result = subprocess.run(check_cmd, capture_output=True, text=True)
            if comp_result.returncode != 0:
                print(f"  [ABORT] Compatibility check failed for {prot}. Skipping execution.\n", flush=True)
                print(comp_result.stdout, flush=True)
                continue
            else:
                print(f"  [PASS] {prot} pipeline is biologically valid.", flush=True)

            subprocess.run([resolve_module_path("main")])

        print("\n=== All Tests Completed Successfully ===", flush=True)

    elif "protocol" in check_pipeline:
        for line in pipeline_lines:
            print("Copying the protocol folder", line, flush=True)
            name = os.path.basename(line)
            url = f"http://evolution6.i3s.up.pt/static/pegi3s/dockerfiles/auto-phylo_protocols/{name}.zip"
            try:
                urllib.request.urlretrieve(url, f"{DATA_DIR}/{name}.zip")
            except Exception:
                pass

    else:
        # ==========================================
        # STANDARD USER EXECUTION MODE
        # ==========================================
        check_cmd = [
            "python3",
            os.path.join(SCRIPT_DIR, "compatibility_check.py"),
            os.path.join(SCRIPT_DIR, "module_defs.conf"),
            os.path.join(SCRIPT_DIR, "compatibility_rules.json"),
            os.path.join(DATA_DIR, "pipeline")
        ]

        comp_result = subprocess.run(check_cmd, capture_output=True, text=True)

        if comp_result.returncode != 0:
            print("  [ABORT] Compatibility check failed. Skipping execution.\n", flush=True)
            print(comp_result.stdout, flush=True)
            return
        else:
            print("  [PASS] User pipeline is biologically valid. Proceeding to execution...\n", flush=True)

        for line in pipeline_lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            command = line.split()[0]
            if resolve_module_path(command) is None:
                print("This is an invalid command:", command, flush=True)
                return
        subprocess.run([resolve_module_path("main")])


if __name__ == "__main__":
    main()
