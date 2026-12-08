// B36: gate counts for the pieces of the subdividable-claims designs (§7.10 of the skill).
// Not a product contract. Each function isolates one cost:
//   split_2in_2out  - design (a): pop up to 2 fraction notes of one claim id, create 2 (to buyer, change to seller)
//   redeem_1in      - design (a): pop 1 fraction note of one claim id (the underlying credit is left out; it is one
//                     balance-note insert, which the token transfer already measures)
//   absent_at_anchor - design (d): one nullifier non-membership proof against the anchor block header
//   merkle_leaf_d10 - design (c): one depth-10 Poseidon2 Merkle path (1,024 leaves)
//   empty           - baseline: subtract it from the others to get the cost of the step alone
use aztec::macros::aztec;

#[aztec]
pub contract B36FractionClaims {
    use aztec::{
        history::nullifier::assert_nullifier_did_not_exist_by,
        macros::{functions::external, notes::note, storage::storage},
        messages::delivery::MessageDelivery,
        note::{note_getter_options::NoteGetterOptions, note_interface::NoteProperties},
        protocol::{address::AztecAddress, hash::{compute_siloed_nullifier, poseidon2_hash}, traits::{Deserialize, Packable, Serialize}},
        state_vars::{Owned, PrivateSet},
        utils::comparison::Comparator,
    };

    // A fraction of claim `claim_id`, owned by its holder (default #[note] nullifier: the holder's nhk_app).
    #[derive(Deserialize, Eq, Packable, Serialize)]
    #[note]
    pub struct FractionNote {
        pub claim_id: Field,
        pub amount: u128,
    }

    #[storage]
    struct Storage<Context> {
        fractions: Owned<PrivateSet<FractionNote, Context>, Context>,
    }

    #[external("private")]
    fn mint(claim_id: Field, amount: u128) {
        let me = self.msg_sender();
        self.storage.fractions.at(me).insert(FractionNote { claim_id, amount }).deliver(
            MessageDelivery::onchain_constrained(),
        );
    }

    #[external("private")]
    fn split_2in_2out(claim_id: Field, amount: u128, to: AztecAddress) {
        let from = self.msg_sender();
        let notes = self.storage.fractions.at(from).pop_notes(NoteGetterOptions::new()
            .select(FractionNote::properties().claim_id, Comparator.EQ, claim_id)
            .set_limit(2));
        let mut sum: u128 = 0;
        for i in 0..2 {
            if i < notes.len() {
                sum += notes.get_unchecked(i).amount;
            }
        }
        assert(sum >= amount, "fractions too small");
        self.storage.fractions.at(to).insert(FractionNote { claim_id, amount }).deliver(
            MessageDelivery::onchain_constrained(),
        );
        self.storage.fractions.at(from).insert(FractionNote { claim_id, amount: sum - amount }).deliver(
            MessageDelivery::onchain_unconstrained(),
        );
    }

    #[external("private")]
    fn redeem_1in(claim_id: Field, amount: u128) {
        let from = self.msg_sender();
        let notes = self.storage.fractions.at(from).pop_notes(NoteGetterOptions::new()
            .select(FractionNote::properties().claim_id, Comparator.EQ, claim_id)
            .select(FractionNote::properties().amount, Comparator.EQ, amount)
            .set_limit(1));
        assert(notes.len() == 1, "fraction not found");
    }

    // Baseline: the fixed cost of any private function with one Field argument.
    #[external("private")]
    fn empty(x: Field) {
        assert(x != 0, "zero");
    }

    #[external("private")]
    fn absent_at_anchor(x: Field) {
        let header = self.context.get_anchor_block_header();
        assert_nullifier_did_not_exist_by(header, compute_siloed_nullifier(self.address, x));
    }

    #[external("private")]
    fn merkle_leaf_d10(root: Field, leaf: Field, index: Field, path: [Field; 10]) {
        let bits: [bool; 10] = index.to_le_bits();
        let mut node = leaf;
        for i in 0..10 {
            let (l, r) = if bits[i] { (path[i], node) } else { (node, path[i]) };
            node = poseidon2_hash([l, r]);
        }
        assert(node == root, "bad path");
    }
}
