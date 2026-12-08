// B4 probe: a value handed from holder to holder in a contract that has no keys.
// open(game_id, first): emits a domain-separated flag nullifier for the game (so a game opens once)
//   and inserts the first note, FieldNote { value: game_id }, into the first holder's Owned<PrivateSet>.
// pass(game_id, next): the caller pops its note for this game (so each hand-over happens once) and
//   inserts the next note into the next holder's set. Both deliveries are onchain_constrained.
// init_single(): control only. Initialises a SinglePrivateMutable, which needs the contract's own
//   nullifier key, so it must fail in a contract deployed without keys.
use aztec::macros::aztec;

#[aztec]
pub contract Handover {
    use aztec::{
        macros::{functions::external, storage::storage},
        messages::delivery::MessageDelivery,
        note::{note_getter_options::NoteGetterOptions, note_interface::NoteProperties},
        protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator},
        state_vars::{Owned, PrivateSet, SinglePrivateMutable},
        utils::comparison::Comparator,
    };
    use field_note::FieldNote;

    global DOM_SEP__GAME_OPEN: u32 = 1234567;

    #[storage]
    struct Storage<Context> {
        holders: Owned<PrivateSet<FieldNote, Context>, Context>,
        single: SinglePrivateMutable<FieldNote, Context>,
    }

    #[external("private")]
    fn open(game_id: Field, first: AztecAddress) {
        self.context.push_nullifier_unsafe(poseidon2_hash_with_separator([game_id], DOM_SEP__GAME_OPEN));
        self.storage.holders.at(first).insert(FieldNote { value: game_id }).deliver(
            MessageDelivery::onchain_constrained(),
        );
    }

    #[external("private")]
    fn pass(game_id: Field, next: AztecAddress) {
        let holder = self.msg_sender();
        let popped = self.storage.holders.at(holder).pop_notes(NoteGetterOptions::new()
            .select(FieldNote::properties().value, Comparator.EQ, game_id)
            .set_limit(1));
        assert(popped.len() == 1, "caller does not hold this game");
        self.storage.holders.at(next).insert(FieldNote { value: game_id }).deliver(
            MessageDelivery::onchain_constrained(),
        );
    }

    #[external("utility")]
    unconstrained fn holds(owner: AztecAddress, game_id: Field) -> bool {
        let notes = self.storage.holders.at(owner).view_notes(aztec::note::note_viewer_options::NoteViewerOptions::new()
            .select(FieldNote::properties().value, Comparator.EQ, game_id));
        notes.len() > 0
    }

    #[external("private")]
    fn init_single(owner: AztecAddress) {
        self.storage.single.initialize(FieldNote { value: 1 }, owner).deliver(MessageDelivery::onchain_constrained());
    }
}
