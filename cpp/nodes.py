# cpp/nodes.py

from lib.nodes import (
    Const,
    DynConst,
    EnvCall,
    Input,
    NodeImpl,
    Op,
    Output,
    ReadReg,
    WriteReg,
)
from lib.operand import Variable
from lib.regfile import Register

from cpp.context import BaseContext
from cpp.types import OperandType


def _cpp_type(var: Variable) -> str:
    return OperandType.gen(var.width)


def decl(var: Variable) -> str:
    return f"{_cpp_type(var)} {var.name}{{0}};"


@NodeImpl.serves(Const)
def _const(node: Const) -> str:
    base = 0 if node.value.startswith(("0x", "0b")) else 10
    value = int(node.value, base) % (1 << node.var.width)
    if value.bit_length() > 64:
        high, low = divmod(value, 1 << 64)
        literal = f"(uint128_t{{{high}ULL}} << 64 | {low}ULL)"
    elif value.bit_length() == 64:
        literal = f"{value}ULL"
    else:
        literal = str(value)
    return f"{_cpp_type(node.var)} {node.var} = {literal};"


@NodeImpl.serves(DynConst)
def _dyn_const(node: DynConst) -> str:
    return f"""{decl(node.out)}
{node.out} = {BaseContext.parameter_name}.{node.name};
"""


@NodeImpl.serves(Input)
def _input(node: Input) -> str:
    return f"""{decl(node.var)}
{node.var} = {node.source.name};
"""


@NodeImpl.serves(Op)
def _op(node: Op) -> str:
    from cpp.func import Func

    return f"""{decl(node.out)}
{node.out} = {Func.from_op(node.op)(*node.args)};
"""


@NodeImpl.serves(ReadReg)
def _read_reg(node: ReadReg) -> str:
    return node.reg.read()


@NodeImpl.serves(WriteReg)
def _write_reg(node: WriteReg) -> str:
    return node.reg.write(node.value)


@NodeImpl.serves(EnvCall)
def _env_call(node: EnvCall) -> str:
    return node.interface(node.inputs, node.out)


@NodeImpl.serves(Output)
def _output(node: Output) -> str:
    if not node.values:
        return "return;"
    if len(node.values) == 1:
        return f"return {node.values[0]};"
    return f"return {{{', '.join(map(str, node.values))}}};"
