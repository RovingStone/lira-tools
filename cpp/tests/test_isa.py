# cpp/tests/test_isa.py

from pathlib import Path
from types import SimpleNamespace

from cpp.isa import IsaEmitter


def test_isa_emitter_init():
    emitter = IsaEmitter(None)
    assert emitter._driver is None


def test_isa_emitter_artifacts(arch, index):
    driver = SimpleNamespace(arch=arch, index=index, interfaces=[])
    out = IsaEmitter(driver).artifacts()
    assert set(out) == {Path("isa.hh")}
    text = out[Path("isa.hh")]
    assert "GENERATED_LIRA_ISA_HH_INCLUDED" in text
    assert "enum class Opcode" in text
    assert "kADD," in text
    assert "uint32_t operand0;" in text
    assert "uint32_t operand1;" in text
    assert "case Opcode::kADD: return 4;" in text
    assert "case Opcode::kADD: return false;" in text


def test_wide_operand_and_address(arch, index):
    arch.instructions[0].operand_sizes = [5, 64]
    arch.pc.width.lanes_base = 64
    driver = SimpleNamespace(arch=arch, index=index, interfaces=[])
    text = IsaEmitter(driver).artifacts()[Path("isa.hh")]
    assert "using Addr = uint64_t;" in text
    assert "uint32_t operand0;" in text
    assert "uint64_t operand1;" in text
