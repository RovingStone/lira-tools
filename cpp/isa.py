# cpp/isa.py
# C++ ISA naming conventions and the ISA header emitter.

from itertools import zip_longest
from pathlib import Path
from typing import Dict

from cpp.emitter import BaseEmitter
from cpp.types import OperandType


class IsaEmitter(BaseEmitter):
    M_INSN = "insn"

    def __init__(self, driver):
        super().__init__(driver, Path(__file__).parent / "templates")

    @staticmethod
    def operand(index: int) -> str:
        return f"{IsaEmitter.M_INSN}.operand{index}"

    def artifacts(self) -> Dict[Path, str]:
        arch = self._driver.arch
        insts = arch.instructions
        slots = zip_longest(*(inst.operand_sizes for inst in insts), fillvalue=0)
        operand_types = [OperandType.gen(max(32, max(slot))) for slot in slots]
        terminator_envs = {
            env.name for env in self._driver.interfaces if env.is_terminator
        }
        terminators = {
            inst.name
            for inst in insts
            if any(
                stmt.kind == "env" and stmt.specifier in terminator_envs
                for stmt in self._driver.index.snippet[inst.semantic].seq
            )
        }
        return {
            Path("isa.hh"): self._templates.render(
                name=Path("isa.hh.jinja"),
                insts=insts,
                operand_types=operand_types,
                addr_type=OperandType.gen(max(32, arch.pc.width.lanes_base)),
                terminators=terminators,
            )
        }
