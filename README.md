
# dicompare

> **NOTE: this repo was mostly AI generated based on the human writted [plan.md](plan.md) file.** 

`dicompare` is a multi-language DICOM testing environment designed to evaluate and compare the behavior of different open-source DICOM libraries. By providing a unified testing framework, it allows developers and researchers to run identical tests across various toolkits to ensure consistency, identify discrepancies, and understand how each library handles different DICOM objects.

Currently supported environments include:
* **C++**: DCMTK + DCMQI
* **Python**: pydicom + highdicom
* **JavaScript**: dcmjs

## Prerequisites

* Docker
* Python 3
* `PyYAML` Python package (`pip install pyyaml`)

## Getting Started

1. **Build the Toolkit Environments**
   Build the Docker images for the languages you want to test. This pulls the source code for the libraries and compiles them within isolated environments.
   ```bash
   ./build-all.sh all
   ```
   *(You can also build individual environments: `./build-all.sh js`, `./build-all.sh python`, or `./build-all.sh cpp`)*

2. **Run the Tests**
   Execute the test runner. It will automatically generate dummy DICOM test data if missing, and run the test cases defined in `tests.yml` against all built environments.
   ```bash
   python3 run_tests.py
   ```

## How It Works

* **`tests.yml`**: Defines the tests in a language-neutral format, including commands, inputs, and expected assertions (e.g., exit codes, standard output).
* **`run_tests.py`**: The test runner. It reads the YAML definitions, maps abstract commands (like `dcmdump` or `anonymizer`) to specific library implementations, and executes them inside the corresponding Docker containers.
* **Dockerfiles**: Each environment (`dicom-cpp`, `dicom-python`, `dicom-js`) has its own Dockerfile to ensure consistent, isolated library dependencies without cluttering your host machine.

## Planned Features (Roadmap)

Based on the project's vision, upcoming features include:

* **AI-Assisted Test Coverage**: Utilizing LLMs (like Gemini) to analyze native tests from one library and adapt them to test equivalent features in other toolkits.
* **Advanced Test Data Sourcing**: Using `idc-index` (Imaging Data Commons) and web search to discover complex, real-world, and edge-case DICOM instances to stress-test the libraries.
* **Human-Readable Dashboards**: Generating an easily readable dashboard for comparing testing results across different toolkits.
* **Standard Verification**: Referring to the DICOM standard automatically to determine the most technically correct interpretation when library outputs diverge.
* **Statistical Sampling**: Intelligent sampling of DICOM data based on IODs and other variations most likely to uncover toolkit differences.