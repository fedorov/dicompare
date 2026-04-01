FROM ubuntu:22.04

# Use ARG to define toolkit versions, allowing them to be overridden at build time.
ARG DCMTK_TAG=master
ARG DCMQI_TAG=master

ENV DEBIAN_FRONTEND=noninteractive

# Install dependencies required to build DCMTK, ITK, and DCMQI
RUN apt-get update && \
    apt-get install -y git cmake g++ build-essential ninja-build python3 python-is-python3 \
    zlib1g-dev libpng-dev libtiff-dev libxml2-dev libssl-dev ca-certificates && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /src

# Build DCMTK from the current source release and install system-wide
RUN git clone --branch ${DCMTK_TAG} --depth 1 https://github.com/DCMTK/dcmtk.git && \
    mkdir dcmtk-build && cd dcmtk-build && \
    cmake -G Ninja ../dcmtk -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr/local && \
    ninja && \
    ninja install && \
    # Clean up build artifacts to keep the image smaller
    cd /src && rm -rf dcmtk dcmtk-build

# Build DCMQI from the current source release using its SuperBuild
# The SuperBuild handles ITK and builds the DCMQI CLI tools (e.g., tid1500reader, itkimage2segimage)
RUN git clone --branch ${DCMQI_TAG} --depth 1 https://github.com/QIICR/dcmqi.git && \
    mkdir dcmqi-build && cd dcmqi-build && \
    cmake -G Ninja ../dcmqi -DCMAKE_BUILD_TYPE=Release -DUSE_SYSTEM_DCMTK=ON && \
    ninja && \
    # Clean up build artifacts to drastically reduce image size
    cd /src && rm -rf dcmqi && \
    rm -rf dcmqi-build/ITK dcmqi-build/ITK-build && \
    find dcmqi-build -type f -name "*.o" -delete

# Add DCMQI binary outputs to PATH
ENV PATH="/src/dcmqi-build/dcmqi-build/bin:/src/dcmqi-build/bin:${PATH}"

CMD ["bash"]