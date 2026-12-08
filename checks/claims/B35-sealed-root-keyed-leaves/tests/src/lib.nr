// B35 tests: per-item-secret leaves under a sealed root.
use aztec::{
    protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator, merkle_tree::MerkleTree, traits::ToField},
    test::helpers::test_environment::TestEnvironment,
};
use sealed_allowlist::{DOM_SEP__ALLOWLIST_LEAF, SealedAllowlist, TREE_DEPTH};

global SECRET_A: Field = 0x1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f80;
global SECRET_B: Field = 0x2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091;
global BLINDING: Field = 0x3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2;

fn keyed_leaf(item: AztecAddress, secret: Field) -> Field {
    poseidon2_hash_with_separator([item.to_field(), secret], DOM_SEP__ALLOWLIST_LEAF)
}
fn unkeyed_leaf(item: AztecAddress) -> Field {
    poseidon2_hash_with_separator([item.to_field()], DOM_SEP__ALLOWLIST_LEAF)
}

// 16 leaves: a at index 3, b at index 9, one blinding leaf at 12, zeros elsewhere.
fn tree_leaves(a: AztecAddress, b: AztecAddress, keyed: bool) -> [Field; 16] {
    let mut leaves = [0; 16];
    leaves[3] = if keyed { keyed_leaf(a, SECRET_A) } else { unkeyed_leaf(a) };
    leaves[9] = if keyed { keyed_leaf(b, SECRET_B) } else { unkeyed_leaf(b) };
    leaves[12] = BLINDING;
    leaves
}

unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress, AztecAddress, MerkleTree<16>) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let c = env.create_light_account();
    let admin = env.create_light_account();
    let list = env.deploy("@sealed_allowlist/SealedAllowlist").without_initializer();
    let tree = MerkleTree::new(tree_leaves(a, b, true));
    env.call_public(admin, SealedAllowlist::at(list).schedule_root(tree.get_root()));
    // move past the 3600 s delay so the root is current at the next anchor
    env.mine_block_at(env.last_block_timestamp() + 3601);
    (env, list, a, b, c, tree)
}

#[test]
unconstrained fn listed_user_proves_membership_with_own_secret() {
    let (env, list, a, b, _c, tree) = setup();
    let path_a: [Field; TREE_DEPTH] = tree.get_sibling_path(3);
    env.call_private(a, SealedAllowlist::at(list).gated_action(SECRET_A, 3, path_a));
    let path_b: [Field; TREE_DEPTH] = tree.get_sibling_path(9);
    env.call_private(b, SealedAllowlist::at(list).gated_action(SECRET_B, 9, path_b));
}

#[test(should_fail_with = "not on the list")]
unconstrained fn listed_user_with_wrong_secret_fails() {
    let (env, list, a, _b, _c, tree) = setup();
    let path_a: [Field; TREE_DEPTH] = tree.get_sibling_path(3);
    env.call_private(a, SealedAllowlist::at(list).gated_action(SECRET_B, 3, path_a));
}

#[test(should_fail_with = "not on the list")]
unconstrained fn unlisted_caller_with_a_listed_users_secret_and_path_fails() {
    let (env, list, _a, _b, c, tree) = setup();
    let path_a: [Field; TREE_DEPTH] = tree.get_sibling_path(3);
    env.call_private(c, SealedAllowlist::at(list).gated_action(SECRET_A, 3, path_a));
}

#[test(should_fail_with = "not on the list")]
unconstrained fn root_not_usable_before_the_delay() {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let admin = env.create_light_account();
    let list = env.deploy("@sealed_allowlist/SealedAllowlist").without_initializer();
    let tree = MerkleTree::new(tree_leaves(a, b, true));
    env.call_public(admin, SealedAllowlist::at(list).schedule_root(tree.get_root()));
    env.mine_block();
    let path_a: [Field; TREE_DEPTH] = tree.get_sibling_path(3);
    env.call_private(a, SealedAllowlist::at(list).gated_action(SECRET_A, 3, path_a));
}

// Someone without the secrets holds all 16 published leaves and knows address a. Recomputing a's
// leaf needs SECRET_A, so its guesses (the unkeyed leaf, or the keyed leaf with secret 0 or with b's
// secret) match no published leaf. Control: with unkeyed leaves the same guess finds a at once.
#[test]
unconstrained fn observer_without_secret_cannot_match_a_known_address() {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let published_keyed = tree_leaves(a, b, true);
    let published_unkeyed = tree_leaves(a, b, false);
    let guesses = [unkeyed_leaf(a), keyed_leaf(a, 0), keyed_leaf(a, SECRET_B)];
    let mut found_keyed = false;
    let mut found_unkeyed = false;
    for g in guesses {
        for i in 0..16 {
            if published_keyed[i] == g { found_keyed = true; }
            if published_unkeyed[i] == g { found_unkeyed = true; }
        }
    }
    assert(!found_keyed, "observer matched a keyed leaf");
    assert(found_unkeyed, "control: unkeyed leaf should be matched");
    // and the owner, holding SECRET_A, does find its own leaf
    assert(published_keyed[3] == keyed_leaf(a, SECRET_A));
}
