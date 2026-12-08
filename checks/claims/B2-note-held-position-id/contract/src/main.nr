// B2 probe: public position bookkeeping keyed by an identifier the public side cannot link to a user.
// Option A (note-held random id): open_position() draws a random id, stores it in a FieldNote in the
//   caller's own Owned<PrivateSet>, and credits the public map under H(SEP_RANDOM, id).
//   add_to_position() reads that note with get_notes (no nullifier) and credits the same key.
// Option B (key-and-counter id): open_keyed(n) credits H(SEP_KEYED, nhk_app, n), with nhk_app the
//   caller's app-siloed nullifier hiding key for this contract, so it can be rebuilt from keys alone.
// Test contract only: amounts are not backed by any token.
use aztec::macros::aztec;

pub global SEP_RANDOM: u32 = 1111111;
pub global SEP_KEYED: u32 = 2222222;

#[aztec]
pub contract Positions {
    use aztec::{
        keys::getters::{get_nhk_app, get_public_keys},
        macros::{functions::{external, only_self, view}, storage::storage},
        messages::delivery::MessageDelivery,
        note::{note_getter_options::NoteGetterOptions, note_viewer_options::NoteViewerOptions},
        oracle::random::random,
        protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator},
        state_vars::{Map, Owned, PrivateSet, PublicMutable},
    };
    use field_note::FieldNote;
    use crate::{SEP_KEYED, SEP_RANDOM};

    #[storage]
    struct Storage<Context> {
        ids: Owned<PrivateSet<FieldNote, Context>, Context>,
        positions: Map<Field, PublicMutable<u128, Context>, Context>,
    }

    #[external("private")]
    fn open_position(amount: u128) {
        let owner = self.msg_sender();
        // Safety: the id only needs to be unpredictable to others; the owner chooses it.
        let id = unsafe { random() };
        self.storage.ids.at(owner).insert(FieldNote { value: id }).deliver(MessageDelivery::onchain_constrained());
        self.enqueue_self.credit(poseidon2_hash_with_separator([id], SEP_RANDOM), amount);
    }

    #[external("private")]
    fn add_to_position(amount: u128) {
        let owner = self.msg_sender();
        let notes = self.storage.ids.at(owner).get_notes(NoteGetterOptions::new().set_limit(1));
        assert(notes.len() == 1, "no position");
        let id = notes.get(0).note.value;
        self.enqueue_self.credit(poseidon2_hash_with_separator([id], SEP_RANDOM), amount);
    }

    #[external("private")]
    fn open_keyed(n: Field, amount: u128) {
        let owner = self.msg_sender();
        let nhk_app = self.context.request_nhk_app(get_public_keys(owner).npk_m_hash);
        self.enqueue_self.credit(poseidon2_hash_with_separator([nhk_app, n], SEP_KEYED), amount);
    }

    #[external("public")]
    #[only_self]
    fn credit(key: Field, amount: u128) {
        let p = self.storage.positions.at(key);
        p.write(p.read() + amount);
    }

    #[external("public")]
    #[view]
    fn position(key: Field) -> u128 {
        self.storage.positions.at(key).read()
    }

    // The keys of the owner's note-held positions, as its PXE sees them.
    #[external("utility")]
    unconstrained fn random_keys(owner: AztecAddress) -> BoundedVec<Field, 10> {
        let notes = self.storage.ids.at(owner).view_notes(NoteViewerOptions::new().set_limit(10));
        let mut keys = BoundedVec::new();
        for i in 0..notes.len() {
            keys.push(poseidon2_hash_with_separator([notes.get(i).value], SEP_RANDOM));
        }
        keys
    }

    // Rebuilds the key-and-counter key from the owner's keys alone.
    #[external("utility")]
    unconstrained fn keyed_key(owner: AztecAddress, n: Field) -> Field {
        let nhk_app = get_nhk_app(get_public_keys(owner).npk_m_hash);
        poseidon2_hash_with_separator([nhk_app, n], SEP_KEYED)
    }

    // Returns the owner's nhk_app for this contract: stands in for a key the owner later shares.
    #[external("utility")]
    unconstrained fn shared_nhk_app(owner: AztecAddress) -> Field {
        get_nhk_app(get_public_keys(owner).npk_m_hash)
    }
}
