// B19 probe: a one-way kill switch with no public function. pause() pushes a contract-emitted
// nullifier (the flag). Every guarded private function proves the flag absent at its anchor with
// assert_nullifier_did_not_exist_by and caps the transaction's expiry at anchor + PAUSE_LAG, so a
// transaction built before the pause can land only until that cap.
// Test contract only: pause() has no admin check.
use aztec::macros::aztec;

pub global PAUSE_FLAG: Field = 0x7a05e;
pub global PAUSE_LAG: u64 = 600;

pub mod guard {
    use aztec::{context::PrivateContext, history::nullifier::assert_nullifier_did_not_exist_by, protocol::hash::compute_siloed_nullifier};
    use crate::{PAUSE_FLAG, PAUSE_LAG};

    pub fn assert_not_paused(context: &mut PrivateContext) {
        let header = context.get_anchor_block_header();
        assert_nullifier_did_not_exist_by(header, compute_siloed_nullifier(context.this_address(), PAUSE_FLAG));
        context.set_expiration_timestamp(header.timestamp() + PAUSE_LAG);
    }
}

#[aztec]
pub contract KillSwitch {
    use aztec::macros::functions::external;
    use crate::{guard::assert_not_paused, PAUSE_FLAG};

    #[external("private")]
    fn pause() {
        self.context.push_nullifier_unsafe(PAUSE_FLAG);
    }

    #[external("private")]
    fn guarded(x: Field) {
        assert_not_paused(self.context);
        self.context.push_nullifier_unsafe(x);
    }
}
