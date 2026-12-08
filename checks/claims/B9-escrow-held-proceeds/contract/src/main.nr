// B9 probe: a two-party swap through an aztec-standards v6.0.0 Escrow whose proceeds stay in the escrow.
// The escrow is deployed with salt = this contract's address, so only this contract can call
// escrow.withdraw. Every escrow-owned note (token notes, terms, proceeds) needs the escrow's keys.
// open(): the maker records the terms in a TermsNote owned by the escrow (the maker has already
//   deposited X with an ordinary transfer to the escrow).
// fill(): the taker pops the terms note, pays Y into the escrow (transfer from the taker, with the
//   taker's authwit for this contract), records a ProceedsNote { maker, token_y, y } owned by the
//   escrow, and withdraws X from the escrow to itself.
// claim_proceeds(): pops the proceeds note and checks the caller is the maker it records (the same
//   check as cancel), then withdraws Y from the escrow to the maker.
// cancel(): pops the terms note and checks the caller is the maker, then returns X.
use aztec::macros::aztec;

pub mod notes {
    use aztec::{macros::notes::note, protocol::{address::AztecAddress, traits::{Deserialize, Packable, Serialize}}};

    #[derive(Deserialize, Eq, Packable, Serialize)]
    #[note]
    pub struct TermsNote {
        pub maker: AztecAddress,
        pub token_x: AztecAddress,
        pub x: u128,
        pub token_y: AztecAddress,
        pub y: u128,
    }

    #[derive(Deserialize, Eq, Packable, Serialize)]
    #[note]
    pub struct ProceedsNote {
        pub maker: AztecAddress,
        pub token_y: AztecAddress,
        pub y: u128,
    }
}

#[aztec]
pub contract EscrowSwap {
    use aztec::{
        macros::{functions::external, storage::storage},
        messages::delivery::MessageDelivery,
        note::note_getter_options::NoteGetterOptions,
        protocol::address::AztecAddress,
        state_vars::{Owned, PrivateSet},
    };
    use crate::notes::{ProceedsNote, TermsNote};
    use escrow::Escrow;
    use token::Token;

    #[storage]
    struct Storage<Context> {
        terms: Owned<PrivateSet<TermsNote, Context>, Context>,
        proceeds: Owned<PrivateSet<ProceedsNote, Context>, Context>,
    }

    #[external("private")]
    fn open(escrow: AztecAddress, token_x: AztecAddress, x: u128, token_y: AztecAddress, y: u128) {
        let maker = self.msg_sender();
        self.storage.terms.at(escrow).insert(TermsNote { maker, token_x, x, token_y, y }).deliver(
            MessageDelivery::onchain_constrained(),
        );
    }

    #[external("private")]
    fn fill(escrow: AztecAddress, nonce: Field) {
        let taker = self.msg_sender();
        let popped = self.storage.terms.at(escrow).pop_notes(NoteGetterOptions::new().set_limit(1));
        assert(popped.len() == 1, "no open terms");
        let t = popped.get(0);
        self.call(Token::at(t.token_y).transfer_private_to_private(taker, escrow, t.y, nonce));
        self.storage.proceeds.at(escrow).insert(ProceedsNote { maker: t.maker, token_y: t.token_y, y: t.y }).deliver(
            MessageDelivery::onchain_constrained(),
        );
        self.call(Escrow::at(escrow).withdraw(t.token_x, t.x, taker));
    }

    #[external("private")]
    fn claim_proceeds(escrow: AztecAddress) {
        let popped = self.storage.proceeds.at(escrow).pop_notes(NoteGetterOptions::new().set_limit(1));
        assert(popped.len() == 1, "no proceeds");
        let p = popped.get(0);
        assert(self.msg_sender() == p.maker, "only the maker");
        self.call(Escrow::at(escrow).withdraw(p.token_y, p.y, p.maker));
    }

    #[external("private")]
    fn cancel(escrow: AztecAddress) {
        let popped = self.storage.terms.at(escrow).pop_notes(NoteGetterOptions::new().set_limit(1));
        assert(popped.len() == 1, "no open terms");
        let t = popped.get(0);
        assert(self.msg_sender() == t.maker, "only the maker");
        self.call(Escrow::at(escrow).withdraw(t.token_x, t.x, t.maker));
    }
}
