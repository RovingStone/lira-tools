from types import SimpleNamespace

import pytest
from lira.arch import Snippet
from lira.ir_ser_txt import deserialize_statement_seq

from decoder.main import DecoderContext


def compile_snippets(index, *definitions):
    for name, body in definitions:
        index.snippet[name] = Snippet(name, [], deserialize_statement_seq(body))
    ctx = DecoderContext({})
    ctx.compile(SimpleNamespace(index=index, interfaces={}), definitions[-1][0], set())
    return ctx


def test_multi_output_helper_with_an_unused_input(index):
    ctx = compile_snippets(
        index,
        (
            "pair",
            "32 value = input 1\n8 flag = const 3\n= output 1 flag\n= output 0 value",
        ),
        (
            "decode",
            "32 word = input 0\n32 value 8 flag = snippet pair word word\n= output _ flag value",
        ),
    )
    assert list(ctx.funcs) == ["pair", "decode"]
    assert ctx.funcs["pair"].body.endswith("return {value, flag};")
    assert "auto [value, flag] = pair(ctx, word);" in ctx.funcs["decode"].body
    inst = SimpleNamespace(
        encoding=SimpleNamespace(decode=["decode"]), operand_sizes=[8, 32]
    )
    assert ctx.operand_assignments(inst) == [
        "std::tie(insn.operand0, insn.operand1) = decode(ctx, machInst);"
    ]


def test_zero_result_helper_and_parameterless_constraint(index):
    ctx = compile_snippets(
        index,
        ("noop", "= output _"),
        ("valid", "= snippet noop\n1 ok = const 1\n= output 0 ok"),
    )
    assert ctx.funcs["noop"].declaration == "void noop(const DecCtx& ctx);"
    assert "noop(ctx);" in ctx.funcs["valid"].body
    assert ctx.decode_word("valid") == "valid(ctx)"


def test_repeated_input_slot(index):
    ctx = compile_snippets(
        index, ("dup", "32 a = input 0\n32 b = input 0\n= output 0 a b")
    )
    assert ctx.funcs["dup"].input_slots == (0,)
    assert ctx.funcs["dup"].output_widths == (32, 32)


@pytest.mark.parametrize(
    "bad_call, error",
    [
        ("8 y = snippet helper", "expected 32-bit input at slot 0"),
        ("8 y = snippet helper x", "expected 32-bit input at slot 0"),
        ("32 y = snippet helper x", "result widths do not match call"),
    ],
)
def test_invalid_helper_call(index, bad_call, error):
    with pytest.raises(ValueError, match=error):
        compile_snippets(
            index,
            ("helper", "32 i = input 0\n8 r = const 2\n= output 0 r"),
            ("decode", f"8 x = const 4\n{bad_call}\n= output 0 y"),
        )
