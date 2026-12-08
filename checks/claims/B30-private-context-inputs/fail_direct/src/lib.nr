// B30, expected to fail to compile: library code reads the non-pub `inputs` field directly.
use aztec::context::PrivateContext;

pub fn protocol_nullifier_direct(context: &mut PrivateContext) -> Field {
    context.inputs.protocol_nullifier
}
