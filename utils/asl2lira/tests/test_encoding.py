import unittest

from lira.arch import Register
from lira.ir import Shape
from lira.ir_builder import ArchBuilder

from utils.asl2lira import lower, main, mra


class EncodingTest(unittest.TestCase):
    def test_variant_mask_and_declared_operations(self):
        # The family fixes bits 31..29; the leaf fixes a separate pair.
        enc = mra.Encoding(
            name="test",
            instr="test",
            fields=[mra.Field("size", 22, 2), mra.Field("Rd", 0, 5)],
            opcode="101" + "x" * 29,
            guard="",
            decode="integer d = UInt(Rd);",
            execute="",
            postdecode="",
        )
        variant = mra.Variant("Test_addsub_imm", enc.name, {"size": "01"})
        reg_x, reg_z = main.build_register_files()
        ctx = lower.Context(reg_x, reg_z)
        store = main.SnippetStore()
        builder = ArchBuilder("test", Register("pc", Shape(64)))
        main.convert_variant(ctx, store, builder, variant, enc)

        (instruction,) = builder.build().instructions
        self.assertEqual(instruction.encoding.const_mask, 0xE0C00000)
        self.assertEqual(instruction.encoding.const_encoding_part, 0xA0400000)
        operations = {
            stmt.specifier
            for snippet in store.snippets
            for stmt in snippet.seq
            if stmt.kind == "op"
        }
        self.assertIn("and_32", operations)
        self.assertIn("extract_low_32_to_5", operations)
        self.assertEqual(operations, {op.name for op in ctx.ops})
