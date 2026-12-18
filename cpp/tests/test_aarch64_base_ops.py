"""Compile the shared bit-vector operations through the AArch64 generator CLI."""

import os
import subprocess
import sys
from pathlib import Path

from lira.arch import Register
from lira.arch_ser_yaml import write_arch
from lira.ir import Shape
from lira.ir_builder import ArchBuilder
from lira.ir_ops import Add, Asr, ExtendSign, ExtendZero, ExtractLow, Lsl, Lsr, Not, Ror


def test_aarch64_bitvector_boundaries(tmp_path):
    arch = ArchBuilder(name="a64", pc=Register("pc", Shape(64)))
    for op in (
        Not(1),
        Lsl(24),
        Lsr(6),
        Asr(6),
        Ror(32),
        Ror(64),
        ExtendZero(64, 65),
        ExtendSign(64, 65),
        Add(65),
        ExtractLow(64, 64),
    ):
        arch.add_operation(op)
    ir_path = tmp_path / "input.yaml"
    write_arch(arch.build(), ir_path)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "cpp.base_ops",
            "--arch-target",
            "AArch64",
            "--ir-path",
            ir_path,
            "--out-dir",
            tmp_path,
        ],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
    source = tmp_path / "check.cc"
    source.write_text("""#include "base_ops.hh"
#include <cassert>

int main() {
    assert(not_1(false) && !not_1(true));
    assert(lsl_24(0x800000, 1) == 0 && lsl_24(1, 24) == 0);
    assert(lsr_6(32, 5) == 1 && lsr_6(32, 6) == 0);
    assert(asr_6(32, 1) == 48 && asr_6(32, 6) == 63 && asr_6(2, 6) == 0);
    assert(ror_32(1, 1) == 0x80000000 && ror_32(1, 32) == 1);
    assert(ror_64(2, 65) == 1 && ror_64(2, 0) == 2);
    const uint128_t high = uint128_t{1} << 64;
    assert(extend_zero_64_to_65(UINT64_MAX) == high - 1);
    assert(extend_sign_64_to_65(UINT64_MAX) == 2 * high - 1);
    assert(add_65(2 * high - 1, 1) == 0);
    assert(extract_low_64_to_64(UINT64_MAX) == UINT64_MAX);
}
""")
    executable = tmp_path / "check"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++20",
            "base_ops.cc",
            source,
            "-o",
            executable,
        ],
        cwd=tmp_path,
        check=True,
    )
    subprocess.run([executable], check=True)
