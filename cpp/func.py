# cpp/func.py

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from lira.arch import Snippet
from lira.arch_utils import ArchIndex
from lira.ir_std import StmtInput

from lib.builders import CodeBuilder
from lib.interface import InterfacesRegistry
from lib.nodes import Output, render_nodes
from lib.operand import Variable
from lib.regfile import RegFileRegistry

import cpp.nodes

from cpp.context import BaseContext
from cpp.types import OperandType


@dataclass
class Func:
    name: str
    ret: str
    params: List[Variable]
    body: str
    ctx: Optional[BaseContext] = None
    input_slots: tuple[int, ...] = ()
    output_widths: tuple[int, ...] = ()

    @staticmethod
    def _arg_params(widths: List[int]) -> List[Variable]:
        return [Variable(f"arg{i}", w) for i, w in enumerate(widths)]

    @classmethod
    def from_op(cls, op) -> "Func":
        body_fn = getattr(type(op), "_cpp_body", None)
        if body_fn is None:
            raise ValueError(f"No C++ body defined for operation {op.name}")
        name = op.semantic_func or op.name

        return cls(
            name=name,
            ret=OperandType.gen(op.outputs[0]),
            params=cls._arg_params(op.inputs),
            body=body_fn(op),
        )

    @classmethod
    def from_env(cls, env) -> "Func":
        ret = OperandType.gen(env.outputs[0]) if env.outputs else OperandType.VOID
        return cls(name=env.name, ret=ret, params=cls._arg_params(env.inputs), body="")

    @staticmethod
    def _snippet_params(snippet: Snippet) -> dict[int, Variable]:
        params = {}
        for stmt in snippet.seq.stmts:
            if stmt.kind == StmtInput.kind:
                slot = int(stmt.specifier)
                (width,) = stmt.outputs_types
                if slot < 0 or (slot in params and params[slot].width != width):
                    raise ValueError(f"{snippet.name}: inconsistent input {slot}")
                params[slot] = Variable(f"arg{slot}", width)
        return dict(sorted(params.items()))

    @classmethod
    def from_snippet(
        cls,
        snippet: Snippet,
        index: ArchIndex,
        params: Optional[List[Variable]] = None,
        ctx: Optional[BaseContext] = None,
        interfaces: Optional[InterfacesRegistry] = None,
        reg_files: Optional[RegFileRegistry] = None,
    ) -> "Func":
        bindings = (
            dict(enumerate(params))
            if params is not None
            else cls._snippet_params(snippet)
        )
        builder = CodeBuilder(
            index, inputs=bindings, interfaces=interfaces, reg_files=reg_files
        )
        nodes = builder.build(snippet.seq)
        results = {}
        for node in nodes:
            if isinstance(node, Output):
                for slot, value in enumerate(node.values, node.slot):
                    if slot in results:
                        raise ValueError(f"{snippet.name}: duplicate output {slot}")
                    results[slot] = value
        if sorted(results) != list(range(len(results))):
            raise ValueError(
                f"{snippet.name}: output slots must start at zero and be consecutive"
            )
        values = [results[i] for i in range(len(results))]
        body = render_nodes(
            [node for node in nodes if not isinstance(node, Output)], ctx=ctx
        )
        types = [OperandType.gen(v.width) for v in values]
        ret = OperandType.VOID
        if len(values) == 1:
            ret = types[0]
            body += f"\nreturn {values[0]};"
        elif values:
            ret = f"std::tuple<{', '.join(types)}>"
            body += f"\nreturn {{{', '.join(map(str, values))}}};"
        return cls(
            snippet.name,
            ret,
            list(bindings.values()),
            body,
            ctx,
            tuple(bindings),
            tuple(v.width for v in values),
        )

    def __call__(self, *args: object) -> str:
        return f"{self.name}({', '.join(str(arg) for arg in args)})"

    @property
    def param_list(self) -> str:
        return ", ".join(f"{OperandType.gen(p.width)} {p.name}" for p in self.params)

    @property
    def signature(self) -> str:
        parts = [self.ctx.param] if self.ctx is not None else []
        if self.params:
            parts.append(self.param_list)
        return ", ".join(p for p in parts if p)

    @property
    def declaration(self) -> str:
        return f"{self.ret} {self.name}({self.signature});"

    @property
    def definition(self) -> str:
        return f"""
{self.ret} {self.name}({self.signature})
{{
{self.body}
}}
"""


def snippet_func(
    index: ArchIndex, name: str, ctx: Optional[BaseContext] = None
) -> Func:
    return Func.from_snippet(snippet=index.snippet[name], index=index, ctx=ctx)


def snippet_funcs(
    index: ArchIndex, names: Iterable[str], ctx: Optional[BaseContext] = None
) -> Dict[str, Func]:
    return {name: snippet_func(index, name, ctx) for name in dict.fromkeys(names)}
