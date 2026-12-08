// B1 probe: can an account call a public function with no msg_sender (hide_msg_sender = true)?
// require_hidden() reverts if a msg_sender is visible, so the transaction lands only when hidden.
// require_visible() is the control: it reverts when the sender is hidden.
// private_noop() is the negative case: the entrypoint must reject hide_msg_sender on a private call.
use aztec::macros::aztec;

#[aztec]
pub contract HiddenSenderProbe {
    use aztec::{
        macros::{functions::external, storage::storage},
        protocol::address::AztecAddress,
        state_vars::PublicMutable,
    };

    #[storage]
    struct Storage<Context> {
        hidden_calls: PublicMutable<Field, Context>,
        last_visible_sender: PublicMutable<AztecAddress, Context>,
    }

    #[external("public")]
    fn require_hidden() {
        assert(self.context.maybe_msg_sender().is_none(), "msg_sender is visible");
        let n = self.storage.hidden_calls.read();
        self.storage.hidden_calls.write(n + 1);
    }

    #[external("public")]
    fn require_visible() {
        let s = self.context.maybe_msg_sender();
        assert(s.is_some(), "msg_sender is hidden");
        self.storage.last_visible_sender.write(s.unwrap());
    }

    #[external("public")]
    fn hidden_calls() -> pub Field {
        self.storage.hidden_calls.read()
    }

    #[external("public")]
    fn last_visible_sender() -> pub AztecAddress {
        self.storage.last_visible_sender.read()
    }

    #[external("private")]
    fn private_noop() {}
}
