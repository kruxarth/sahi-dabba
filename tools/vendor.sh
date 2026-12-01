#!/bin/bash
# Copy the browser runtime into vendor/ from the pinned npm packages (tools/ml/package-lock.json):
# transformers.js 4.3.2 and the plain CPU WebAssembly build of ONNX Runtime Web it depends on.
# vendor/ is not in git (third-party minified bundles and a 14 MB binary); run this once after cloning.
set -e
cd "$(dirname "$0")/ml"
[ -d node_modules/@huggingface/transformers ] || npm ci
mkdir -p ../../vendor/ort
cp node_modules/@huggingface/transformers/dist/transformers.min.js ../../vendor/
cp node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm ../../vendor/ort/
ls -la ../../vendor ../../vendor/ort
