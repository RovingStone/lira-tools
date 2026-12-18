#!/usr/bin/env python3

# Loads the LIRA IR and emits the C++ instruction decoder sources

import argparse
from pathlib import Path

import cpp.base_ops
from cpp.context import BaseContext, context, emit
from cpp.func import Func
from cpp.isa import IsaEmitter
from lib.driver import Driver
from lib.nodes import SnippetCall
from lib.operand import Variable
from lib.target import import_target_modules
from lib.templates import Templates

from lira.ir_std import StmtKind


@context(name="DecCtx")
class DecoderContext(BaseContext):
    const_mask = Variable(width=32, name="const_mask")
    const_encoding_part = Variable(width=32, name="const_encoding_part")

    def __init__(self, features):
        self.features = features
        self.funcs = {}

    @property
    def fields(self):
        return super().fields + [Variable(name, 1) for name in self.features.values()]

    def initializer(self, encoding) -> str:
        return super().initializer(
            const_mask=encoding.const_mask,
            const_encoding_part=encoding.const_encoding_part,
            **{name: f"options.{name}" for name in self.features.values()},
        )

    @emit(StmtKind.DYN_CONST, "const_mask")
    def read_mask(self, node):
        return self.assign(node, self.const_mask)

    @emit(StmtKind.DYN_CONST, "const_encoding_part")
    def read_encoding_part(self, node):
        return self.assign(node, self.const_encoding_part)

    @emit(StmtKind.ENV)
    def read_feature(self, node):
        feature = self.features.get(node.interface.name)
        if feature is None or node.inputs or node.out is None or node.out.width != 1:
            raise ValueError(
                f"unsupported decoder environment call {node.interface.name}"
            )
        return f"bool {node.out} = ctx.{feature};"

    def compile(self, driver, name, visiting):
        if name in self.funcs:
            return
        if name in visiting:
            raise ValueError(f"recursive decoder snippet {name}")
        snippet = driver.index.snippet[name]
        visiting.add(name)
        for stmt in snippet.seq.stmts:
            if stmt.shape.lanes_base != 1 or stmt.shape.lanes_mult:
                raise ValueError(f"{name}: expected scalar decoder statements")
            if stmt.kind == StmtKind.SNIPPET:
                self.compile(driver, stmt.specifier, visiting)
        visiting.remove(name)
        self.funcs[name] = Func.from_snippet(
            snippet, driver.index, ctx=self, interfaces=driver.interfaces
        )

    def call(self, name, args):
        func = self.funcs[name]
        for slot, param in zip(func.input_slots, func.params, strict=True):
            if slot >= len(args) or args[slot].width != param.width:
                raise ValueError(
                    f"{name}: expected {param.width}-bit input at slot {slot}"
                )
        return func(self.parameter_name, *(args[slot] for slot in func.input_slots))

    @emit(StmtKind.SNIPPET)
    def call_helper(self, node: SnippetCall):
        func = self.funcs[node.name]
        if tuple(out.width for out in node.outputs) != func.output_widths:
            raise ValueError(f"{node.name}: snippet result widths do not match call")
        expr = self.call(node.name, node.inputs)
        if not node.outputs:
            return f"{expr};"
        targets = (
            str(node.outputs[0])
            if len(node.outputs) == 1
            else f"[{', '.join(map(str, node.outputs))}]"
        )
        return f"auto {targets} = {expr};"

    def decode_word(self, name):
        return self.call(name, [Variable("machInst", 32)])

    def operand_assignments(self, inst):
        widths = []
        result = []
        for name in inst.encoding.decode:
            func = self.funcs[name]
            start = len(widths)
            widths.extend(func.output_widths)
            fields = [IsaEmitter.operand(i) for i in range(start, len(widths))]
            expr = self.decode_word(name)
            if fields:
                lhs = (
                    fields[0] if len(fields) == 1 else f"std::tie({', '.join(fields)})"
                )
                expr = f"{lhs} = {expr}"
            result.append(f"{expr};")
        if widths != inst.operand_sizes:
            raise ValueError(
                f"{inst.name}: decode widths {widths} differ from operands {inst.operand_sizes}"
            )
        return result


def main() -> None:
    ap = argparse.ArgumentParser(description="C++ instruction decoder code generator")
    ap.add_argument("--ir-path", required=True, type=Path, help="Path to LIRA IR")
    ap.add_argument(
        "--out-dir",
        required=True,
        type=Path,
        help="Directory for the generated sources",
    )
    ap.add_argument(
        "--arch-target",
        required=True,
        help="Target architecture",
    )
    args = ap.parse_args()

    target = import_target_modules(args.arch_target)
    driver = Driver(args.ir_path)
    templates = Templates(Path(__file__).parent / "templates")
    ctx = DecoderContext(getattr(target, "DECODE_FEATURES", {}))
    insts = driver.arch.instructions
    for inst in insts:
        enc = inst.encoding
        for name in enc.decode:
            ctx.compile(driver, name, set())
        if enc.constraint_decode:
            ctx.compile(driver, enc.constraint_decode, set())
            if ctx.funcs[enc.constraint_decode].output_widths != (1,):
                raise ValueError(f"{inst.name}: decode constraint must return one bit")

    isa_emitter = IsaEmitter(driver)

    artifacts = {
        **isa_emitter.artifacts(),
        Path("decoder.hh"): templates.render(
            name=Path("decoder.hh.jinja"), features=ctx.features
        ),
        Path("decoder.cc"): templates.render(
            name=Path("decoder.cc.jinja"),
            insts=insts,
            ctx=ctx,
        ),
    }

    Driver.write_artifacts(args.out_dir, artifacts)


if __name__ == "__main__":
    main()
