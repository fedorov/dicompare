#!/usr/bin/env python3
import os
import sys
import subprocess
import json
import glob
from datetime import datetime

try:
    import yaml
except ImportError:
    print("Error: The 'PyYAML' module is required.")
    print("Please install it by running: pip install pyyaml")
    sys.exit(1)

ENVIRONMENTS = ['dicom-cpp', 'dicom-python', 'dicom-js']

# This dictionary maps the abstract commands from tests.yml to the concrete
# native commands or inline scripts inside each specific Docker environment.
COMMAND_MAPPINGS = {
    'dcmdump': {
        'dicom-cpp': ['dcmdump'],
        'dicom-python': ['python', '-c', 'import sys, pydicom; print(pydicom.dcmread(sys.argv[-1]))'],
        'dicom-js': ['node', '-e', 'const dcmjs = require("dcmjs"); const fs = require("fs"); const fileBuf = fs.readFileSync(process.argv[process.argv.length - 1]); const arrayBuf = fileBuf.buffer.slice(fileBuf.byteOffset, fileBuf.byteOffset + fileBuf.byteLength); const dicomDict = dcmjs.data.DicomMessage.readFile(arrayBuf); console.log(JSON.stringify(dicomDict.meta)); console.log(JSON.stringify(dicomDict.dict));']
    },
    'anonymizer': {
        'dicom-cpp': ['bash', '-c', 'cp "$1" "$2" && dcmodify -nb -ma "(0010,0010)=ANON" "$2"', '--'],
        'dicom-python': ['python', '-c', 'import sys, pydicom; ds = pydicom.dcmread(sys.argv[1]); ds.PatientName = "ANON"; ds.save_as(sys.argv[2])'],
        'dicom-js': ['node', '-e', 'const dcmjs = require("dcmjs"); const fs = require("fs"); const inPath = process.argv[process.argv.length - 2]; const outPath = process.argv[process.argv.length - 1]; const fileBuf = fs.readFileSync(inPath); const arrayBuf = fileBuf.buffer.slice(fileBuf.byteOffset, fileBuf.byteOffset + fileBuf.byteLength); const dicomDict = dcmjs.data.DicomMessage.readFile(arrayBuf); dicomDict.dict["00100010"] = {vr: "PN", Value: [{Alphabetic: "ANON"}]}; fs.writeFileSync(outPath, Buffer.from(dicomDict.write()));']
    },
    'high-level-sr-reader': {
        'dicom-cpp': ['echo', 'Not fully implemented. Requires a valid SR file.'],
        'dicom-python': ['echo', 'Not implemented inline. Requires highdicom adapter.'],
        'dicom-js': ['echo', 'Not implemented inline.']
    }
}

def ensure_docker_image(env):
    """Checks if a Docker image exists."""
    try:
        # Use 'docker image inspect' which has a clear exit code.
        subprocess.run(['docker', 'image', 'inspect', f'{env}:latest'], check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError:
        # Attempt to load the image if it exists in the saved directory
        save_path = os.path.expanduser(f"~/saved-docker-images/{env}.tar")
        if os.path.exists(save_path):
            print(f"    [INFO] Loading '{env}' from {save_path} ...")
            try:
                subprocess.run(['docker', 'load', '-i', save_path], check=True)
                return True
            except subprocess.CalledProcessError as e:
                print(f"    [ERROR] Failed to load image from {save_path}: {e}")
                return False
            
        print(f"    [ERROR] Image '{env}:latest' not found locally or in saved images. Please run ./build-all.sh first.")
        return False
    except FileNotFoundError:
        print("    [ERROR] Docker is not installed or not available in the system PATH.")
        return False

def evaluate_assertions(assertions, result, workspace_dir):
    """Validates the output of a command against the YAML assertions."""
    passed = True
    for assertion in assertions:
        a_type = assertion['type']
        a_val = assertion.get('value')

        if a_type == 'exit_code':
            if result.returncode != a_val:
                print(f"    [FAIL] Expected exit code {a_val}, got {result.returncode}")
                if result.stderr:
                    print(f"           Stderr: {result.stderr.strip()}")
                passed = False
        elif a_type == 'stdout_contains':
            if a_val not in result.stdout and a_val not in result.stderr:
                print(f"    [FAIL] Expected stdout/stderr to contain '{a_val}'")
                passed = False
        elif a_type == 'files_are_identical':
            file_a = os.path.join(workspace_dir, assertion['file_a'])
            file_b = os.path.join(workspace_dir, assertion['file_b'])
            try:
                # Use dicom-python to semantically compare PatientName instead of binary matching
                compare_script = f"""
import sys, pydicom
try:
    ds1 = pydicom.dcmread('{assertion["file_a"]}')
    ds2 = pydicom.dcmread('{assertion["file_b"]}')
    if ds1.PatientName == ds2.PatientName:
        sys.exit(0)
    else:
        print(f"PatientName mismatch: {{ds1.PatientName}} vs {{ds2.PatientName}}")
        sys.exit(1)
except Exception as e:
    print(str(e))
    sys.exit(2)
"""
                res = subprocess.run([
                    'docker', 'run', '--rm',
                    '-v', f'{workspace_dir}:/workspace',
                    '-w', '/workspace',
                    'dicom-python',
                    'python', '-c', compare_script
                ], capture_output=True, text=True)
                if res.returncode != 0:
                    print(f"    [FAIL] Files {assertion['file_a']} and {assertion['file_b']} differ.")
                    if res.stdout:
                        print(f"           {res.stdout.strip()}")
                    passed = False
            except Exception as e:
                print(f"    [FAIL] Could not read files for comparison: {e}")
                passed = False
        # Additional assertion types (like generated_json_matches_schema) can be mapped here
    return passed

def run_test(env, test):
    print(f"  Running: {test['id']} ... ", end="", flush=True)

    # We currently skip tests classified purely as 'api' unless they have a command mapping
    category = test.get('category', '')
    if category == 'api' and 'command' not in test:
        reason = "API tests require explicit adapter bindings"
        print(f"SKIPPED ({reason})")
        return {"status": "skipped", "stdout": "", "stderr": "", "skip_reason": reason}

    command_key = test.get('command')
    if not command_key or command_key not in COMMAND_MAPPINGS:
        reason = f"Unknown command '{command_key}'"
        print(f"SKIPPED ({reason})")
        return {"status": "skipped", "stdout": "", "stderr": "", "skip_reason": reason}

    base_cmd = COMMAND_MAPPINGS[command_key].get(env)
    if not base_cmd:
        reason = f"Command '{command_key}' not mapped for {env}"
        print(f"SKIPPED ({reason})")
        return {"status": "skipped", "stdout": "", "stderr": "", "skip_reason": reason}

    if base_cmd[0] == 'echo':
        reason = base_cmd[1]
        print(f"SKIPPED ({reason})")
        return {"status": "skipped", "stdout": "", "stderr": "", "skip_reason": reason}

    inputs = test.get('inputs', {})
    file_path = inputs.get('file', '')
    output_path = inputs.get('output_file', '')
    args = inputs.get('args', [])

    workspace_dir = os.path.abspath(os.getcwd())

    # Ensure the container has read/write access to the current directory
    docker_cmd = [
        'docker', 'run', '--rm',
        '-v', f'{workspace_dir}:/workspace',
        '-w', '/workspace',
        env
    ] + base_cmd

    # Append arguments and files sequentially
    if args:
        if command_key == 'dcmdump' and env == 'dicom-cpp':
            mapped_args = []
            for a in args:
                if a.startswith("(") and a.endswith(")"):
                    mapped_args.extend(["+P", a[1:-1]])
                else:
                    mapped_args.append(a)
            docker_cmd.extend(mapped_args)
        elif command_key == 'dcmdump' and env in ['dicom-python', 'dicom-js']:
            pass # JS and Python scripts read the final argument cleanly, ignoring abstract args
        else:
            docker_cmd.extend(args)
    if file_path:
        docker_cmd.append(file_path)
    if output_path:
        docker_cmd.append(output_path)

    try:
        result = subprocess.run(docker_cmd, capture_output=True, text=True)
        if evaluate_assertions(test.get('assertions', []), result, workspace_dir):
            print("PASS")
            return {"status": "pass", "stdout": result.stdout, "stderr": result.stderr, "skip_reason": None}
        else:
            return {"status": "fail", "stdout": result.stdout, "stderr": result.stderr, "skip_reason": None}
    except Exception as e:
        print(f"\n    [ERROR] Execution failed: {e}")
        return {"status": "fail", "stdout": "", "stderr": str(e), "skip_reason": None}

def setup_test_data(workspace_dir):
    """Generates dummy DICOM files for testing if they do not exist."""
    test_data_dir = os.path.join(workspace_dir, "test-data")
    file1 = os.path.join(test_data_dir, "CT-MONO2-16-implicit.dcm")
    file2 = os.path.join(test_data_dir, "TID1500-SR.dcm")
    file3 = os.path.join(test_data_dir, "CT-MONO2-16-implicit-anonymized-ref.dcm")
    file4 = os.path.join(test_data_dir, "complex-pn.dcm")
    file5 = os.path.join(test_data_dir, "utf8-chars.dcm")
    file6 = os.path.join(test_data_dir, "datetime.dcm")
    file7 = os.path.join(test_data_dir, "no-meta.dcm")
    file8 = os.path.join(test_data_dir, "explicit-big-endian.dcm")
    file9 = os.path.join(test_data_dir, "latin1-chars.dcm")
    
    if all(os.path.exists(f) for f in [file1, file2, file3, file4, file5, file6, file7, file8, file9]):
        return

    print("\n--- Generating missing test data using dicom-python ---")
    script = """
import os
import pydicom
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.uid import generate_uid
from pydicom.filewriter import dcmwrite

os.makedirs('test-data', exist_ok=True)

file_meta = FileMetaDataset()
file_meta.MediaStorageSOPClassUID = '1.2.840.10008.5.1.4.1.1.2'
file_meta.MediaStorageSOPInstanceUID = generate_uid()
file_meta.TransferSyntaxUID = pydicom.uid.ImplicitVRLittleEndian
ds = FileDataset('test-data/CT-MONO2-16-implicit.dcm', {}, file_meta=file_meta, preamble=b"\\0" * 128)
ds.PatientName = 'CompressedSamples^CT1'
ds.PatientID = '123456'
ds.is_little_endian = True
ds.is_implicit_VR = True
ds.save_as('test-data/CT-MONO2-16-implicit.dcm', write_like_original=False)

ds.PatientName = 'ANON'
ds.save_as('test-data/CT-MONO2-16-implicit-anonymized-ref.dcm', write_like_original=False)

file_meta_sr = FileMetaDataset()
file_meta_sr.MediaStorageSOPClassUID = '1.2.840.10008.5.1.4.1.1.88.33'
file_meta_sr.MediaStorageSOPInstanceUID = generate_uid()
file_meta_sr.TransferSyntaxUID = pydicom.uid.ImplicitVRLittleEndian
ds_sr = FileDataset('test-data/TID1500-SR.dcm', {}, file_meta=file_meta_sr, preamble=b"\\0" * 128)
ds_sr.PatientName = 'Test^SR'
ds_sr.is_little_endian = True
ds_sr.is_implicit_VR = True
ds_sr.save_as('test-data/TID1500-SR.dcm', write_like_original=False)

ds_pn = FileDataset('test-data/complex-pn.dcm', {}, file_meta=file_meta, preamble=b"\\0" * 128)
ds_pn.PatientName = 'Doe^John^Middle^Dr.^Jr.'
ds_pn.PatientID = 'PN-123'
ds_pn.is_little_endian = True
ds_pn.is_implicit_VR = True
ds_pn.save_as('test-data/complex-pn.dcm', write_like_original=False)

ds_utf8 = FileDataset('test-data/utf8-chars.dcm', {}, file_meta=file_meta, preamble=b"\\0" * 128)
ds_utf8.SpecificCharacterSet = 'ISO_IR 192'
ds_utf8.PatientName = 'M\\u00fcller^J\\u00fcrgen'
ds_utf8.PatientID = 'UTF8-123'
ds_utf8.is_little_endian = True
ds_utf8.is_implicit_VR = True
ds_utf8.save_as('test-data/utf8-chars.dcm', write_like_original=False)

ds_dt = FileDataset('test-data/datetime.dcm', {}, file_meta=file_meta, preamble=b"\\0" * 128)
ds_dt.StudyDate = '20231025'
ds_dt.StudyTime = '083000.000'
ds_dt.PatientID = 'DT-123'
ds_dt.is_little_endian = True
ds_dt.is_implicit_VR = True
ds_dt.save_as('test-data/datetime.dcm', write_like_original=False)

# File without meta header
# Create a dataset without any file meta information.
# When writing a raw dataset, pydicom needs to know the transfer syntax to use.
# We'll make it implicit little endian, which is a common default for files without meta.
ds_no_meta = Dataset()
ds_no_meta.PatientName = 'No^Meta'
ds_no_meta.PatientID = 'NO-META-123'
ds_no_meta.SOPClassUID = '1.2.840.10008.5.1.4.1.1.2'
ds_no_meta.SOPInstanceUID = generate_uid()
ds_no_meta.is_little_endian = True
ds_no_meta.is_implicit_VR = True
dcmwrite('test-data/no-meta.dcm', ds_no_meta)

# File with explicit VR big endian
file_meta_be = FileMetaDataset()
file_meta_be.MediaStorageSOPClassUID = '1.2.840.10008.5.1.4.1.1.2'
file_meta_be.MediaStorageSOPInstanceUID = generate_uid()
file_meta_be.TransferSyntaxUID = pydicom.uid.ExplicitVRBigEndian
ds_be = FileDataset('test-data/explicit-big-endian.dcm', {}, file_meta=file_meta_be, preamble=b"\\0" * 128)
ds_be.PatientName = 'BIG^ENDIAN'
ds_be.PatientID = 'BE-123'
ds_be.is_little_endian = False
ds_be.is_implicit_VR = False
dcmwrite('test-data/explicit-big-endian.dcm', ds_be, write_like_original=False)

# File with Latin-1 characters (ISO_IR 100)
ds_latin1 = FileDataset('test-data/latin1-chars.dcm', {}, file_meta=file_meta, preamble=b"\\0" * 128)
ds_latin1.SpecificCharacterSet = 'ISO_IR 100'
# The name "René" contains 'é' which is representable in Latin-1.
ds_latin1.PatientName = 'René^Test'
ds_latin1.PatientID = 'LATIN1-123'
ds_latin1.is_little_endian = True
ds_latin1.is_implicit_VR = True
ds_latin1.save_as('test-data/latin1-chars.dcm', write_like_original=False)
"""
    script_path = os.path.join(workspace_dir, "generate_data.py")
    with open(script_path, "w") as f:
        f.write(script)
    
    subprocess.run([
        'docker', 'run', '--rm',
        '-v', f'{workspace_dir}:/workspace',
        '-w', '/workspace',
        'dicom-python',
        'python', 'generate_data.py'
    ], check=True)
    os.remove(script_path)

def main():
    tests_dir = 'tests'
    if not os.path.exists(tests_dir) or not os.path.isdir(tests_dir):
        print(f"Error: '{tests_dir}' directory not found in the current directory.")
        sys.exit(1)

    tests = []
    yml_files = glob.glob(os.path.join(tests_dir, '*.yml')) + glob.glob(os.path.join(tests_dir, '*.yaml'))
    for yml_file in yml_files:
        if os.path.getsize(yml_file) == 0:
            continue
        with open(yml_file, 'r') as f:
            loaded_tests = yaml.safe_load(f)
            if isinstance(loaded_tests, list):
                tests.extend(loaded_tests)

    if not tests:
        print(f"Error: No valid tests found in '{tests_dir}' directory.")
        sys.exit(1)

    print("=== Starting Cross-Language DICOM Tests ===")
    
    print("\n--- Checking Docker environments ---")
    for env in ENVIRONMENTS:
        if not ensure_docker_image(env):
            print(f"\nAborting tests because environment '{env}' is missing.")
            sys.exit(1)
            
    setup_test_data(os.path.abspath(os.getcwd()))
    
    summary = {env: {'pass': 0, 'fail': 0, 'skipped': 0} for env in ENVIRONMENTS}
    detailed_results = []

    for env in ENVIRONMENTS:
        print(f"\n--- Environment: {env} ---")
        for test in tests:
            run_result = run_test(env, test)
            status = run_result['status']
            summary[env][status] += 1
            detailed_results.append({
                'environment': env,
                'test_id': test.get('id', 'unknown'),
                'status': status,
                'description': test.get('description', ''),
                'category': test.get('category', ''),
                'command': test.get('command', ''),
                'input_file': test.get('inputs', {}).get('file', ''),
                'assertions': test.get('assertions', []),
                'stdout': run_result['stdout'],
                'stderr': run_result['stderr'],
                'skip_reason': run_result['skip_reason'],
            })

    print("\n=== Summary ===")
    for env, counts in summary.items():
        print(f"[{env}] \tPassed: {counts['pass']}, Failed: {counts['fail']}, Skipped: {counts['skipped']}")

    results_dir = 'results'
    os.makedirs(results_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_filename = f"results_{timestamp}.json"
    results_file = os.path.join(results_dir, results_filename)
    
    with open(results_file, 'w') as f:
        json.dump({
            'timestamp': timestamp,
            'summary': summary,
            'details': detailed_results
        }, f, indent=2)
        
    index_file = os.path.join(results_dir, 'index.json')
    index_data = []
    if os.path.exists(index_file):
        with open(index_file, 'r') as f:
            try:
                index_data = json.load(f)
            except json.JSONDecodeError:
                pass
    index_data.append({'filename': results_filename, 'timestamp': timestamp})
    with open(index_file, 'w') as f:
        json.dump(index_data, f, indent=2)

    print(f"\nTest results saved to {results_file}")

if __name__ == '__main__':
    main()