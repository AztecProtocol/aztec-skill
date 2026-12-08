// B30 probe: can library code holding only `&mut PrivateContext` learn the transaction's protocol
// nullifier? `inputs` is not pub, but `finish()` is pub and returns PrivateCircuitPublicInputs,
// whose `protocol_nullifier` is pub. finish() takes the context by value, so calling it on a copy
// leaves the caller's context untouched.
use aztec::macros::aztec;

pub mod lib {
    use aztec::context::PrivateContext;

    // Library-style code: only the context reference, no macro-provided `inputs`.
    pub fn protocol_nullifier_via_finish(context: &mut PrivateContext) -> Field {
        let copy: PrivateContext = *context;
        copy.finish().protocol_nullifier
    }
}

#[aztec]
pub contract InputsProbe {
    use aztec::macros::{functions::external, storage::storage};
    use aztec::state_vars::PublicMutable;
    use crate::lib::protocol_nullifier_via_finish;

    #[storage]
    struct Storage<Context> {
        dummy: PublicMutable<Field, Context>,
    }

    // Returns [macro-provided inputs.protocol_nullifier, library value via finish()]. Also pushes a
    // nullifier after the library call, to show the real context still works afterwards.
    #[external("private")]
    fn both() -> [Field; 2] {
        let from_lib = protocol_nullifier_via_finish(self.context);
        self.context.push_nullifier_unsafe(from_lib + 1);
        [inputs.protocol_nullifier, from_lib]
    }

    // Calls itself in a nested private call and returns both frames' library values.
    #[external("private")]
    fn outer_and_nested() -> [Field; 2] {
        let outer = protocol_nullifier_via_finish(self.context);
        let nested = self.call_self.both();
        [outer, nested[1]]
    }
}
