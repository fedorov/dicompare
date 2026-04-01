#!/bin/bash

# This script builds the Docker images for the multi-language DICOM testing environment.
# It will exit immediately if any command fails.
set -e

# Define toolkit versions centrally
DCMJS_TAG="v0.50.1"
PYDICOM_TAG="v3.0.2"
HIGHDICOM_TAG="v0.27.0"
DCMTK_TAG="DCMTK-3.7.0"
DCMQI_TAG="v1.5.0"

BUILD_JS=false
BUILD_PYTHON=false
BUILD_CPP=false

if [ "$#" -eq 0 ]; then
  BUILD_JS=true
  BUILD_PYTHON=true
  BUILD_CPP=true
else
  for arg in "$@"; do
    case $arg in
      js) BUILD_JS=true ;;
      python) BUILD_PYTHON=true ;;
      cpp) BUILD_CPP=true ;;
      all) BUILD_JS=true; BUILD_PYTHON=true; BUILD_CPP=true ;;
      *) echo "Unknown target: $arg. Available targets: js, python, cpp, all" && exit 1 ;;
    esac
  done
fi

SAVE_DIR="$HOME/saved-docker-images"
mkdir -p "$SAVE_DIR"

if [ "$BUILD_JS" = true ]; then
  echo "--- Building JavaScript DICOM environment (dicom-js) ---"
  docker build \
    --build-arg DCMJS_TAG=${DCMJS_TAG} \
    -t dicom-js \
    -f Dockerfile.js .
  echo "--- Saving dicom-js to $SAVE_DIR/dicom-js.tar ---"
  docker save -o "$SAVE_DIR/dicom-js.tar" dicom-js:latest
fi

if [ "$BUILD_PYTHON" = true ]; then
  echo "--- Building Python DICOM environment (dicom-python) ---"
  docker build \
    --build-arg PYDICOM_TAG=${PYDICOM_TAG} \
    --build-arg HIGHDICOM_TAG=${HIGHDICOM_TAG} \
    -t dicom-python \
    -f Dockerfile.python .
  echo "--- Saving dicom-python to $SAVE_DIR/dicom-python.tar ---"
  docker save -o "$SAVE_DIR/dicom-python.tar" dicom-python:latest
fi

if [ "$BUILD_CPP" = true ]; then
  echo "--- Building C++ DICOM environment (dicom-cpp) ---"
  docker build \
    --build-arg DCMTK_TAG=${DCMTK_TAG} \
    --build-arg DCMQI_TAG=${DCMQI_TAG} \
    -t dicom-cpp \
    -f Dockerfile.cpp .
  echo "--- Saving dicom-cpp to $SAVE_DIR/dicom-cpp.tar ---"
  docker save -o "$SAVE_DIR/dicom-cpp.tar" dicom-cpp:latest
fi

echo "--- All requested DICOM environments built successfully! ---"