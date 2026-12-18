# cpp/base_ops.py

from lira.arch import Operation
from lira.ir_ops import (
    Add,
    And,
    Asr,
    BinaryOp,
    Clz,
    CmpOp,
    Ctz,
    DivS,
    DivU,
    Eq,
    ExtendOp,
    ExtendSign,
    ExtendZero,
    ExtractLow,
    ExtractLowOp,
    Lsl,
    Lsr,
    Mul,
    Ne,
    Neg,
    Not,
    Orr,
    Popcnt,
    RemS,
    RemU,
    Reverse,
    Ror,
    Select,
    Sge,
    Sgt,
    Sle,
    Slt,
    Sub,
    TernaryOp,
    Uge,
    Ugt,
    Ule,
    Ult,
    UnaryOp,
    Xor,
)

from cpp import render as _render
from cpp.types import OperandType


def render_base_ops(operations) -> tuple:
    from cpp.func import Func

    funcs = [Func.from_op(op) for op in operations]
    decls = "\n".join(f.declaration for f in funcs)
    defs = "\n".join(f.definition for f in funcs)
    hh = _render("base_ops.hh.jinja", decls=decls)
    cc = _render("base_ops.cc.jinja", defs=defs)
    return hh, cc


def _signed(op: Operation) -> str:
    return OperandType.gen(op.inputs[0], signed=True)


def _in_type(op: Operation) -> str:
    return OperandType.gen(op.inputs[0])


def _out_type(op: Operation) -> str:
    return OperandType.gen(op.outputs[0])


def _mask(width: int) -> str:
    if width <= 64:
        return f"0x{(1 << width) - 1:x}ULL"
    return f"(~uint128_t{{0}} >> {128 - width})"


def _result(op: Operation, expression: str) -> str:
    # Conversion to a native unsigned type truncates on return. bool instead
    # tests for nonzero, and non-native widths have extra storage bits.
    width = op.outputs[0]
    if width == 1 or OperandType.bits(width) != width:
        expression = f"({expression}) & {_mask(width)}"
    return f"return {expression};\n"


def _unsigned_arg(width: int) -> str:
    # Avoid signed integer promotion on arithmetic using uint8_t/uint16_t.
    return "uint32_t{arg0}" if width < 32 else "arg0"


def _lsl(op: Operation) -> str:
    width = op.inputs[0]
    return f"if (arg1 >= {width}) return 0;\n" + _result(
        op, f"{_unsigned_arg(width)} << arg1"
    )


def _lsr(op: Operation) -> str:
    return f"return arg1 >= {op.inputs[0]} ? 0 : arg0 >> arg1;\n"


def _asr(op: Operation) -> str:
    width = op.inputs[0]
    # Fill vacated bits from the logical sign bit (which may be below the
    # C++ storage type's sign bit). Cap the shift before doing it in C++.
    return f"""const auto shift = arg1 >= {width} ? {width - 1} : arg1;
const auto mask = {_mask(width)};
const auto sign = mask ^ (mask >> 1);
return (arg0 >> shift) | ((arg0 & sign) ? mask ^ (mask >> shift) : 0);
"""


def _ror(op: Operation) -> str:
    width = op.inputs[0]
    return f"const auto shift = arg1 % {width};\nif (!shift) return arg0;\n" + _result(
        op, f"(arg0 >> shift) | ({_unsigned_arg(width)} << ({width} - shift))"
    )


def _extend_sign(op: Operation) -> str:
    iw = op.inputs[0]
    ow = op.outputs[0]
    if ow != OperandType.bits(ow):
        # Extend only up to the IR width. Upper padding bits must stay zero.
        sign = f"({_mask(iw)} ^ ({_mask(iw)} >> 1))"
        return f"return arg0 & {sign} ? arg0 | ({_mask(ow)} ^ {_mask(iw)}) : arg0;\n"
    t = _out_type(op)
    return f"""
{t} val = arg0 & ((({t})1 << {iw}) - 1);
{t} sign = (val >> ({iw} - 1)) & 1;
if (sign)
    return val | (~((({t})1 << {iw}) - 1));
else
    return val;
"""


def _extend_zero(op: Operation) -> str:
    iw = op.inputs[0]
    if iw == OperandType.bits(iw):
        return "return arg0;\n"
    t = _out_type(op)
    return f"return arg0 & ((({t})1 << {iw}) - 1);\n"


def _extract_low(op: Operation) -> str:
    ow = op.outputs[0]
    if ow != 1 and ow == OperandType.bits(ow):
        return "return arg0;\n"
    t = _in_type(op)
    return f"return arg0 & ((({t})1 << {ow}) - 1);\n"


def _clz(op: Operation) -> str:
    width = op.inputs[0]
    if width == 128:
        return """
if (arg0 == 0) return 128;
uint64_t hi = (uint64_t)(arg0 >> 64);
if (hi) return clz_64(hi);
else return 64 + clz_64((uint64_t)arg0);
"""
    mask = {8: "0x80", 16: "0x8000", 32: "0x80000000", 64: "0x8000000000000000ULL"}[
        width
    ]
    return f"""
if (arg0 == 0) return {width};
unsigned n = 0;
while ((arg0 & {mask}) == 0) {{
  arg0 <<= 1;
  n++;
}}
return n;
"""


def _ctz(op: Operation) -> str:
    width = op.inputs[0]
    if width == 128:
        return """
if (arg0 == 0) return 128;
uint64_t lo = (uint64_t)arg0;
if (lo) return ctz_64(lo);
else return 64 + ctz_64((uint64_t)(arg0 >> 64));
"""
    return f"""
if (arg0 == 0) return {width};
unsigned n = 0;
while ((arg0 & 1) == 0) {{
    arg0 >>= 1;
    n++;
}}
return n;
"""


def _popcnt(op: Operation) -> str:
    return {
        8: """
unsigned cnt = 0;
while (arg0) {
    cnt += arg0 & 1;
    arg0 >>= 1;
}
return cnt;
""",
        16: "return popcnt_8(arg0 & 0xFF) + popcnt_8((arg0 >> 8) & 0xFF);\n",
        32: "return popcnt_16(arg0 & 0xFFFF) + popcnt_16((arg0 >> 16) & 0xFFFF);\n",
        64: "return popcnt_32(arg0 & 0xFFFFFFFF) + popcnt_32((arg0 >> 32) & 0xFFFFFFFF);\n",
        128: "return popcnt_64((uint64_t)arg0) + popcnt_64((uint64_t)(arg0 >> 64));\n",
    }[op.inputs[0]]


def _reverse(op: Operation) -> str:
    return {
        8: """
arg0 = ((arg0 & 0xF0) >> 4) | ((arg0 & 0x0F) << 4);
arg0 = ((arg0 & 0xCC) >> 2) | ((arg0 & 0x33) << 2);
arg0 = ((arg0 & 0xAA) >> 1) | ((arg0 & 0x55) << 1);
return arg0;
""",
        16: """
arg0 = ((arg0 & 0xFF00) >> 8) | ((arg0 & 0x00FF) << 8);
arg0 = ((arg0 & 0xF0F0) >> 4) | ((arg0 & 0x0F0F) << 4);
arg0 = ((arg0 & 0xCCCC) >> 2) | ((arg0 & 0x3333) << 2);
arg0 = ((arg0 & 0xAAAA) >> 1) | ((arg0 & 0x5555) << 1);
return arg0;
""",
        32: """
arg0 = ((arg0 & 0xFFFF0000) >> 16) | ((arg0 & 0x0000FFFF) << 16);
arg0 = ((arg0 & 0xFF00FF00) >> 8) | ((arg0 & 0x00FF00FF) << 8);
arg0 = ((arg0 & 0xF0F0F0F0) >> 4) | ((arg0 & 0x0F0F0F0F) << 4);
arg0 = ((arg0 & 0xCCCCCCCC) >> 2) | ((arg0 & 0x33333333) << 2);
arg0 = ((arg0 & 0xAAAAAAAA) >> 1) | ((arg0 & 0x55555555) << 1);
return arg0;
""",
        64: """
arg0 = ((arg0 & 0xFFFFFFFF00000000ULL) >> 32) | ((arg0 & 0x00000000FFFFFFFFULL) << 32);
arg0 = ((arg0 & 0xFFFF0000FFFF0000ULL) >> 16) | ((arg0 & 0x0000FFFF0000FFFFULL) << 16);
arg0 = ((arg0 & 0xFF00FF00FF00FF00ULL) >> 8) | ((arg0 & 0x00FF00FF00FF00FFULL) << 8);
arg0 = ((arg0 & 0xF0F0F0F0F0F0F0F0ULL) >> 4) | ((arg0 & 0x0F0F0F0F0F0F0F0FULL) << 4);
arg0 = ((arg0 & 0xCCCCCCCCCCCCCCCCULL) >> 2) | ((arg0 & 0x3333333333333333ULL) << 2);
arg0 = ((arg0 & 0xAAAAAAAAAAAAAAAAULL) >> 1) | ((arg0 & 0x5555555555555555ULL) << 1);
return arg0;
""",
        128: """
uint64_t lo = (uint64_t)arg0;
uint64_t hi = (uint64_t)(arg0 >> 64);
return ((uint128_t)reverse_64(lo) << 64) | reverse_64(hi);
""",
    }[op.inputs[0]]


def _include(cls: type) -> None:
    cls._cpp_body = None


for _cls in (
    Operation,
    UnaryOp,
    BinaryOp,
    CmpOp,
    TernaryOp,
    ExtendOp,
    ExtractLowOp,
    Select,
):
    _include(_cls)


Not._cpp_body = lambda self: (
    "return !arg0;\n" if self.inputs[0] == 1 else _result(self, "~arg0")
)
Neg._cpp_body = lambda self: _result(self, "-arg0")
Add._cpp_body = lambda self: _result(self, "arg0 + arg1")
Sub._cpp_body = lambda self: _result(self, "arg0 - arg1")
Mul._cpp_body = lambda self: _result(self, f"{_unsigned_arg(self.inputs[0])} * arg1")
And._cpp_body = lambda self: "return arg0 & arg1;\n"
Orr._cpp_body = lambda self: "return arg0 | arg1;\n"
Xor._cpp_body = lambda self: "return arg0 ^ arg1;\n"

Lsl._cpp_body = _lsl
Lsr._cpp_body = _lsr
Asr._cpp_body = _asr
Ror._cpp_body = _ror
Eq._cpp_body = lambda self: "return (arg0 == arg1) ? 1 : 0;\n"
Ne._cpp_body = lambda self: "return (arg0 != arg1) ? 1 : 0;\n"
Slt._cpp_body = (
    lambda self: f"return (({_signed(self)})arg0 < ({_signed(self)})arg1) ? 1 : 0;\n"
)
Sle._cpp_body = (
    lambda self: f"return (({_signed(self)})arg0 <= ({_signed(self)})arg1) ? 1 : 0;\n"
)
Sgt._cpp_body = (
    lambda self: f"return (({_signed(self)})arg0 > ({_signed(self)})arg1) ? 1 : 0;\n"
)
Sge._cpp_body = (
    lambda self: f"return (({_signed(self)})arg0 >= ({_signed(self)})arg1) ? 1 : 0;\n"
)
Ult._cpp_body = lambda self: "return (arg0 < arg1) ? 1 : 0;\n"
Ule._cpp_body = lambda self: "return (arg0 <= arg1) ? 1 : 0;\n"
Ugt._cpp_body = lambda self: "return (arg0 > arg1) ? 1 : 0;\n"
Uge._cpp_body = lambda self: "return (arg0 >= arg1) ? 1 : 0;\n"
DivU._cpp_body = lambda self: "return (arg1 == 0) ? arg2 : arg0 / arg1;\n"

DivS._cpp_body = (
    lambda self: f"return (arg1 == 0) ? arg2 : ({_in_type(self)})(({_signed(self)})arg0 / ({_signed(self)})arg1);\n"
)

RemU._cpp_body = lambda self: "if (arg1 == 0) return arg0;\nreturn arg0 % arg1;\n"

RemS._cpp_body = lambda self: f"""\
if (arg1 == 0) return arg0;
{_signed(self)} res = ({_signed(self)})arg0 % ({_signed(self)})arg1;
return ({_in_type(self)})res;
"""

Select._cpp_body = lambda self: "return arg0 ? arg1 : arg2;\n"
ExtendSign._cpp_body = _extend_sign
ExtendZero._cpp_body = _extend_zero
ExtractLow._cpp_body = _extract_low
Popcnt._cpp_body = _popcnt
Ctz._cpp_body = _ctz
Clz._cpp_body = _clz
Reverse._cpp_body = _reverse


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from lib.target import import_target_modules
    from lira.arch_ser_yaml import read_arch

    ap = argparse.ArgumentParser(
        description="Generate base operations C++ implementation from LIRA IR"
    )
    ap.add_argument("--ir-path", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument(
        "--arch-target",
        required=True,
        help="Target architecture name",
    )
    args = ap.parse_args()

    import_target_modules(args.arch_target)

    arch = read_arch(args.ir_path)
    hh, cc = render_base_ops(arch.operations)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "base_ops.hh").write_text(hh)
    (args.out_dir / "base_ops.cc").write_text(cc)
