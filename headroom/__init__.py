"""Headroom — Reversible context compression proxy.

Sits before the model as a reversible compression proxy, reducing
token-heavy payloads (build logs, JSON blobs, stacktraces, RAG output)
by 60-95% without changing the model's responses. Originals are cached
for decompression on demand.

Usage:
    from headroom.compressor import HeadroomCompressor
    hc = HeadroomCompressor()
    compressed = hc.compress(messages)
    decompressed = hc.decompress(chunk_id)
"""
