"""Decides where every layer result lies in the memory of the chip, and stores that in the .tflite file.

TensorFlow Lite Micro plans the memory itself, but leaves gaps: this network then needs 600 KB, and the largest
RAM of the STM32H747 has 512 KB. It follows a plan that is in the file under the name OfflineMemoryAllocation.
"""

import numpy as np
from tensorflow.lite.python import schema_py_generated as schema
from tensorflow.lite.tools import flatbuffer_utils

NAME = "OfflineMemoryAllocation"
SIZES = {schema.TensorType.INT8: 1, schema.TensorType.INT32: 4, schema.TensorType.FLOAT32: 4}


def lifetimes(model):
    """Rows of tensor, bytes, first and last operation that needs it."""
    graph = model.subgraphs[0]
    first, last = {}, {}
    for tensor in graph.inputs:
        first[tensor] = last[tensor] = 0
    for index, operation in enumerate(graph.operators):
        for tensor in operation.outputs:
            first[tensor] = last[tensor] = index
        for tensor in operation.inputs:
            if tensor in first:
                last[tensor] = index
    for tensor in graph.outputs:
        last[tensor] = len(graph.operators)
    rows = []
    for tensor in first:
        item = graph.tensors[tensor]
        size = int(np.prod(item.shape)) * SIZES[item.type]
        rows.append((tensor, (size + 15) // 16 * 16, first[tensor], last[tensor]))
    return rows


def place(rows):
    """Each result goes to the lowest free place. Returns the offsets and the end of the highest one."""
    placed, offsets = [], {}
    for tensor, size, start, end in rows:
        at = 0
        for low, high in sorted((o, o + s) for o, s, a, b in placed if a <= end and start <= b):
            if at + size <= low:
                break
            at = max(at, high)
        placed.append((at, size, start, end))
        offsets[tensor] = at
    return offsets, max(o + s for o, s, _, _ in placed)


def plan(content, tries=20000):
    model = flatbuffer_utils.convert_bytearray_to_object(bytearray(content))
    rows = lifetimes(model)
    least = max(sum(size for _, size, a, b in rows if a <= step <= b) for step in range(len(rows) + 1))
    rng = np.random.default_rng(95)
    order = sorted(rows, key=lambda row: -row[1])
    best = place(order)
    for _ in range(tries):
        if best[1] == least:
            break
        # Mostly by size, with some disorder
        noise = rng.uniform(0.3, 1.0, len(rows))
        order = [rows[i] for i in np.argsort([-row[1] * n for row, n in zip(rows, noise)])]
        best = min(best, place(order), key=lambda result: result[1])
    offsets, end = best
    print(f"memory for the layers: {end} bytes, the largest pair needs {least}")

    table = [1, 0, len(model.subgraphs[0].tensors)]
    table += [offsets.get(i, -1) for i in range(len(model.subgraphs[0].tensors))]
    buffer = schema.BufferT()
    buffer.data = np.frombuffer(np.array(table, "<i4").tobytes(), np.uint8)
    model.buffers.append(buffer)
    entry = schema.MetadataT()
    entry.name, entry.buffer = NAME, len(model.buffers) - 1
    model.metadata = (model.metadata or []) + [entry]
    return bytes(flatbuffer_utils.convert_object_to_bytearray(model))
