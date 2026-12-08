// B5 tests: owner claims against an issuer's Merkle root.
use aztec::{
    protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator, merkle_tree::MerkleTree, traits::ToField},
    test::helpers::test_environment::TestEnvironment,
};
use issuer_claim::{DEPTH, DOM_SEP__ALLOC_LEAF, IssuerClaim};

fn leaf(owner: AztecAddress, allocation_id: Field, amount: Field) -> Field {
    poseidon2_hash_with_separator([owner.to_field(), allocation_id, amount], DOM_SEP__ALLOC_LEAF)
}

// a: allocation 1 (100) at index 0 and allocation 2 (50) at index 1; b: allocation 1 (70) at index 2.
unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress, AztecAddress, MerkleTree<8>) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let c = env.create_light_account();
    let issuer = env.create_light_account();
    let mut leaves = [0; 8];
    leaves[0] = leaf(a, 1, 100);
    leaves[1] = leaf(a, 2, 50);
    leaves[2] = leaf(b, 1, 70);
    let tree = MerkleTree::new(leaves);
    let k = env.deploy("@issuer_claim/IssuerClaim").without_initializer();
    env.call_public(issuer, IssuerClaim::at(k).set_root(tree.get_root()));
    (env, k, a, b, c, tree)
}

#[test]
unconstrained fn owner_claims_each_allocation_once() {
    let (env, k, a, b, _c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    let p1: [Field; DEPTH] = tree.get_sibling_path(1);
    let p2: [Field; DEPTH] = tree.get_sibling_path(2);
    env.call_private(a, IssuerClaim::at(k).claim(1, 100, 0, p0));
    assert(env.execute_utility(IssuerClaim::at(k).balance_of(a)) == 100);
    env.call_private(a, IssuerClaim::at(k).claim(2, 50, 1, p1));
    assert(env.execute_utility(IssuerClaim::at(k).balance_of(a)) == 150);
    env.call_private(b, IssuerClaim::at(k).claim(1, 70, 2, p2));
    assert(env.execute_utility(IssuerClaim::at(k).balance_of(b)) == 70);
}

#[test(should_fail_with = "duplicate nullifier")]
unconstrained fn second_claim_of_same_allocation_fails() {
    let (env, k, a, _b, _c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    env.call_private(a, IssuerClaim::at(k).claim(1, 100, 0, p0));
    env.call_private(a, IssuerClaim::at(k).claim(1, 100, 0, p0));
}

#[test(should_fail_with = "not in the issuer's tree")]
unconstrained fn wrong_path_fails() {
    let (env, k, a, _b, _c, tree) = setup();
    let p1: [Field; DEPTH] = tree.get_sibling_path(1);
    env.call_private(a, IssuerClaim::at(k).claim(1, 100, 0, p1));
}

#[test(should_fail_with = "not in the issuer's tree")]
unconstrained fn wrong_amount_fails() {
    let (env, k, a, _b, _c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    env.call_private(a, IssuerClaim::at(k).claim(1, 1000, 0, p0));
}

#[test(should_fail_with = "not in the issuer's tree")]
unconstrained fn other_account_cannot_claim_owners_leaf() {
    let (env, k, _a, _b, c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    env.call_private(c, IssuerClaim::at(k).claim(1, 100, 0, p0));
}

#[test]
unconstrained fn immutable_variant_claims_once() {
    let (env, k, a, _b, _c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    env.call_private(a, IssuerClaim::at(k).claim_immutable(1, 100, 0, p0));
    assert(env.execute_utility(IssuerClaim::at(k).grant_of(a)) == 100);
}

#[test(should_fail_with = "duplicate nullifier")]
unconstrained fn immutable_variant_second_claim_fails() {
    let (env, k, a, _b, _c, tree) = setup();
    let p0: [Field; DEPTH] = tree.get_sibling_path(0);
    let p1: [Field; DEPTH] = tree.get_sibling_path(1);
    env.call_private(a, IssuerClaim::at(k).claim_immutable(1, 100, 0, p0));
    env.call_private(a, IssuerClaim::at(k).claim_immutable(2, 50, 1, p1));
}
