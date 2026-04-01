FROM node:lts-slim

# Use ARG to define toolkit versions
ARG DCMJS_TAG=master

RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /src

# Clone a specific version of dcmjs, build it, and install it globally
RUN git clone --branch ${DCMJS_TAG} --depth 1 https://github.com/dcmjs-org/dcmjs.git && \
    cd dcmjs && \
    npm install && \
    npm run build && \
    npm pack && \
    npm install -g ./*.tgz && \
    # Clean up to reduce image size
    cd /src && rm -rf dcmjs && npm cache clean --force

ENV NODE_PATH=/usr/local/lib/node_modules

CMD ["bash"]