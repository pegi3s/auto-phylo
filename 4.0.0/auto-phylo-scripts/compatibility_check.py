import sys
import os
import json
import configparser
import re


def load_tool_groups(conf_filepath):
    """Reads module_defs.conf. Hard-crashes if the file is missing to prevent silent bypasses."""
    if not os.path.exists(conf_filepath):
        print(f"[FATAL ERROR] Cannot find {conf_filepath}. Validation aborted.")
        sys.exit(1)

    config = configparser.ConfigParser(strict=False)
    config.read(conf_filepath)

    tool_groups = {}
    for section in config.sections():
        if 'compatibility_group' in config[section]:
            tool_groups[section] = config[section]['compatibility_group']
    return tool_groups


def load_group_rules(rules_filepath):
    """Reads the compatibility_rules.json file. Hard-crashes if missing."""
    if not os.path.exists(rules_filepath):
        print(f"[FATAL ERROR] Cannot find {rules_filepath}. Validation aborted.")
        sys.exit(1)

    with open(rules_filepath, 'r') as f:
        return json.load(f)


def detect_initial_data_type(directory_path, first_tool_group, group_rules):
    """Determines the data type of the starting dir by inspecting the files in it."""
    if os.path.isdir(directory_path):
        files = [f for f in os.listdir(directory_path) if not f.startswith('.')]

        if files:
            sample_file = os.path.join(directory_path, files[0])

            if sample_file.endswith(('.nwk', '.tree', '.newick')):
                return 'Newick'

            is_fasta = sample_file.endswith(('.fasta', '.fa', '.fna', '.nuc_aligned', '.popset', '.txt'))

            # If not obvious by extension, sniff the file for the FASTA '>' header
            if not is_fasta:
                try:
                    with open(sample_file, 'r', encoding='utf-8-sig', errors='ignore') as f:
                        if f.read(1) == '>':
                            is_fasta = True
                except:
                    pass

            if is_fasta:
                is_aligned = False
                if sample_file.endswith('.nuc_aligned'):
                    is_aligned = True
                else:
                    try:
                        with open(sample_file, 'r', encoding='utf-8-sig', errors='ignore') as f:
                            for line in f:
                                line = line.strip()
                                if line and not line.startswith('>'):
                                    if '-' in line:
                                        is_aligned = True
                                        break
                    except:
                        pass
                return 'AlignedFASTA' if is_aligned else 'UnalignedFASTA'

    # Strict Fallback: Assume it's unaligned if unknown. Do not blindly trust the tool.
    return 'UnalignedFASTA'


def get_dynamic_output_from_config(pipeline_filepath: str, tool_name: str) -> str:
    """Reads the config file to determine the output data type for ConfigDependent tools."""
    config_path = os.path.join(os.path.dirname(pipeline_filepath), "config")
    content = ""

    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8-sig") as f:
            content = f.read()

    if tool_name == "tree_collapse" or tool_name == "Tree_Collapser":
        match = re.search(r"^\s*tc_output\s*=\s*(.*)", content, flags=re.MULTILINE)
        if match:
            user_choice = match.group(1).strip().strip("'\"")
            if user_choice == "2":
                return "AlignedFASTA"
        return "Newick"

    return "Unknown"


def validate_pipeline(pipeline_filepath: str, tool_groups: dict, group_rules: dict):
    directory_states = {}

    try:
        # Strip hidden Windows characters
        with open(pipeline_filepath, 'r', encoding="utf-8-sig") as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f'[ERROR] Could not find the pipeline file: {pipeline_filepath}')
        return False

    for step_number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        parts = line.split()

        # Strip 'split N' modifiers
        if 'split' in parts:
            split_idx = parts.index('split')
            if split_idx + 1 < len(parts) and parts[split_idx + 1].isdigit():
                del parts[split_idx:split_idx + 2]

        tool_name = parts[0]
        tool_group = tool_groups.get(tool_name, "Universal_Wildcard")
        group_rule = group_rules.get(tool_group, {"inputs": ["Any"], "outputs": ["Any"]})

        expected_inputs = group_rule['inputs']
        expected_outputs = group_rule['outputs']

        if step_number == 1:
            initial_input_dir = parts[1]
            actual_dir_path = os.path.join(os.path.dirname(pipeline_filepath), initial_input_dir)
            detected_type = detect_initial_data_type(actual_dir_path, tool_group, group_rules)
            directory_states[initial_input_dir] = {detected_type}

        if tool_name == 'CGA':
            actual_inputs = [parts[1]]
            actual_outputs = [parts[2], parts[3]] if len(parts) > 3 else [parts[2]]
        elif len(parts) == 4:
            actual_inputs = [parts[1], parts[2]]
            actual_outputs = [parts[3]]
        elif len(parts) == 3:
            actual_inputs = [parts[1]]
            actual_outputs = [parts[2]]
        else:
            actual_inputs = [parts[1]]
            actual_outputs = [parts[-1]]

        for req_type in expected_inputs:
            if req_type == "Any":
                continue

            missing_folders = [f for f in actual_inputs if f not in directory_states]
            if missing_folders:
                print(f'\n[PIPELINE ERROR] Step {step_number} failed on {tool_name}.')
                print(f'The input directory ({missing_folders[0]}) has not been generated by any previous step.')
                return False

            if req_type == "AnyFASTA":
                found_fasta = any(
                    "AlignedFASTA" in directory_states[folder] or "UnalignedFASTA" in directory_states[folder] for
                    folder in actual_inputs)
                if not found_fasta:
                    print(f'\n[COMPATIBILITY ERROR] Step {step_number} failed on "{tool_name}" (Group: {tool_group}).')
                    print(f'  - Group Requires: FASTA format (Aligned or Unaligned)')
                    return False
                continue

            found_exact = any(req_type in directory_states[folder] for folder in actual_inputs)
            if not found_exact:
                provided_types = {folder: list(directory_states[folder]) for folder in actual_inputs}
                print(f'\n[COMPATIBILITY ERROR] Step {step_number} failed on "{tool_name}" (Group: {tool_group}).')
                print(f'  - Group Requires: {req_type}')
                print(f'  - Provided folders contain: {provided_types}')
                return False

        for i, output_folder in enumerate(actual_outputs):
            if output_folder not in directory_states:
                directory_states[output_folder] = set()

            if expected_outputs[0] == "Any" or expected_outputs[0] == "SameAsInput":
                if actual_inputs and actual_inputs[0] in directory_states:
                    directory_states[output_folder].update(directory_states[actual_inputs[0]])
                else:
                    directory_states[output_folder].add("Unknown")

            elif expected_outputs[0] == "ConfigDependent":
                produced_type = get_dynamic_output_from_config(pipeline_filepath, tool_name)
                if produced_type == "Unknown":
                    print(f'[COMPATIBILITY ERROR] Step {step_number} failed on "{tool_name}".')
                    print(
                        f'Cannot determine output type. Please check if the config file exists and contains a valid parameter.')
                    return False
                directory_states[output_folder].add(produced_type)
            else:
                produced_type = expected_outputs[i] if i < len(expected_outputs) else expected_outputs[0]
                directory_states[output_folder].add(produced_type)

    print(f'[SUCCESS] Pipeline "{pipeline_filepath}" is valid and compatible!')
    return True


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(f'Usage: python3 compatibility_check.py <module_defs.conf> <compatibility_rules.json> <pipeline_file>')
        sys.exit(1)

    conf_file = sys.argv[1]
    rules_file = sys.argv[2]
    pipeline_file = sys.argv[3]

    tools_to_group = load_tool_groups(conf_file)
    group_to_rules = load_group_rules(rules_file)

    is_valid = validate_pipeline(pipeline_file, tools_to_group, group_to_rules)
    if not is_valid:
        sys.exit(1)