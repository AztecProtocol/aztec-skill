// B5 probe: the owner claims against an issuer commitment. The issuer publishes only a Merkle root
// (PublicImmutable); it never inserts notes. Each leaf is H(DOM, owner, allocation_id, amount).
// claim(): the caller (the owner) proves its leaf is under the root, spends a SingleUseClaim keyed by
//   (allocation_id, owner) so the allocation is claimed once, and adds the amount to its own
//   Owned<PrivateMutable> balance note (initialize_or_replace), delivered to itself.
// claim_immutable(): the PrivateImmutable variant, where the owner's initialisation nullifier is the
//   only once-only guard (one allocation per owner).
// Test contract only: set_root() has no issuer check.
use aztec::macros::aztec;

pub global DOM_SEP__ALLOC_LEAF: u32 = 3456789;
pub global DEPTH: u32 = 3;

pub mod leaf {
    use aztec::protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator, merkle_tree::root_from_sibling_path, traits::ToField};
    use crate::{DEPTH, DOM_SEP__ALLOC_LEAF};

    pub fn check_leaf(root: Field, owner: AztecAddress, allocation_id: Field, amount: Field, index: Field, path: [Field; DEPTH]) {
        let leaf = poseidon2_hash_with_separator([owner.to_field(), allocation_id, amount], DOM_SEP__ALLOC_LEAF);
        assert(root_from_sibling_path(leaf, index, path) == root, "not in the issuer's tree");
    }
}

#[aztec]
pub contract IssuerClaim {
    use aztec::{
        macros::{functions::external, storage::storage},
        messages::delivery::MessageDelivery,
        protocol::address::AztecAddress,
        state_vars::{Map, Owned, PrivateImmutable, PrivateMutable, PublicImmutable, SingleUseClaim},
    };
    use field_note::FieldNote;
    use crate::{leaf::check_leaf, DEPTH};

    #[storage]
    struct Storage<Context> {
        root: PublicImmutable<Field, Context>,
        claims: Map<Field, Owned<SingleUseClaim<Context>, Context>, Context>,
        balance: Owned<PrivateMutable<FieldNote, Context>, Context>,
        grant: Owned<PrivateImmutable<FieldNote, Context>, Context>,
    }

    #[external("public")]
    fn set_root(root: Field) {
        self.storage.root.initialize(root);
    }

    #[external("private")]
    fn claim(allocation_id: Field, amount: Field, index: Field, path: [Field; DEPTH]) {
        let owner = self.msg_sender();
        check_leaf(self.storage.root.read(), owner, allocation_id, amount, index, path);
        self.storage.claims.at(allocation_id).at(owner).claim();
        self.storage.balance.at(owner).initialize_or_replace(|old: Option<FieldNote>| {
            let prev = if old.is_some() { old.unwrap().value } else { 0 };
            FieldNote { value: prev + amount }
        }).deliver(MessageDelivery::onchain_constrained());
    }

    #[external("private")]
    fn claim_immutable(allocation_id: Field, amount: Field, index: Field, path: [Field; DEPTH]) {
        let owner = self.msg_sender();
        check_leaf(self.storage.root.read(), owner, allocation_id, amount, index, path);
        self.storage.grant.at(owner).initialize(FieldNote { value: amount }).deliver(MessageDelivery::onchain_constrained());
    }

    #[external("utility")]
    unconstrained fn balance_of(owner: AztecAddress) -> Field {
        if self.storage.balance.at(owner).is_initialized() { self.storage.balance.at(owner).view_note().value } else { 0 }
    }

    #[external("utility")]
    unconstrained fn grant_of(owner: AztecAddress) -> Field {
        self.storage.grant.at(owner).view_note().value
    }
}
