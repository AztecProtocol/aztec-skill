// B35 probe: a sealed-root allowlist whose leaves are keyed with a per-item secret.
// The admin keeps the tree offchain; each leaf is H(DOM, item, secret_i) and the secret reaches the
// item's owner at enrolment (in a grant note in the real design). The root sits in a
// DelayedPublicMutable (the sealed root of skill §5.16), read in private.
// gated_action() proves, in private, that the caller's own address with the secret it supplies is a
// leaf under the current root. Test contract only: schedule_root() has no admin check.
use aztec::macros::aztec;

pub global DOM_SEP__ALLOWLIST_LEAF: u32 = 7654321;
pub global TREE_DEPTH: u32 = 4;

#[aztec]
pub contract SealedAllowlist {
    use aztec::{
        macros::{functions::external, storage::storage},
        protocol::{hash::poseidon2_hash_with_separator, merkle_tree::root_from_sibling_path, traits::ToField},
        state_vars::{DelayedPublicMutable, PublicMutable},
    };
    use crate::{DOM_SEP__ALLOWLIST_LEAF, TREE_DEPTH};

    global ROOT_DELAY: u64 = 3600;

    #[storage]
    struct Storage<Context> {
        root: DelayedPublicMutable<Field, ROOT_DELAY, Context>,
        actions: PublicMutable<Field, Context>,
    }

    #[external("public")]
    fn schedule_root(new_root: Field) {
        self.storage.root.schedule_value_change(new_root);
    }

    #[external("private")]
    fn gated_action(secret: Field, leaf_index: Field, sibling_path: [Field; TREE_DEPTH]) {
        let item = self.msg_sender();
        let leaf = poseidon2_hash_with_separator([item.to_field(), secret], DOM_SEP__ALLOWLIST_LEAF);
        let root = root_from_sibling_path(leaf, leaf_index, sibling_path);
        assert(root == self.storage.root.get_current_value(), "not on the list");
    }
}
