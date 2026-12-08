// B2 tests: note-held random position id against the key-and-counter id.
use aztec::{protocol::{address::AztecAddress, hash::poseidon2_hash_with_separator}, test::helpers::test_environment::TestEnvironment};
use positions::{Positions, SEP_KEYED};

unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let c = env.create_light_account();
    let p = env.deploy("@positions/Positions").without_initializer();
    (env, p, a, c)
}

// The id lives in a's note; a later call reads it without nullifying it and credits the same key.
#[test]
unconstrained fn note_held_id_is_reused_without_nullifying() {
    let (env, p, a, _c) = setup();
    env.call_private(a, Positions::at(p).open_position(5));
    let keys = env.execute_utility(Positions::at(p).random_keys(a));
    assert(keys.len() == 1);
    let key = keys.get(0);
    assert(env.view_public(Positions::at(p).position(key)) == 5);
    env.call_private(a, Positions::at(p).add_to_position(7));
    env.call_private(a, Positions::at(p).add_to_position(1));
    assert(env.view_public(Positions::at(p).position(key)) == 13);
    // the note is still there (a read, not a pop)
    assert(env.execute_utility(Positions::at(p).random_keys(a)).len() == 1);
}

// Control: an account with no position note cannot add (its scope has no note).
#[test(should_fail_with = "no position")]
unconstrained fn caller_without_note_cannot_add() {
    let (env, p, a, c) = setup();
    env.call_private(a, Positions::at(p).open_position(5));
    env.call_private(c, Positions::at(p).add_to_position(7));
}

// Two positions get two unrelated keys.
#[test]
unconstrained fn two_positions_two_keys() {
    let (env, p, a, _c) = setup();
    env.call_private(a, Positions::at(p).open_position(5));
    env.call_private(a, Positions::at(p).open_position(9));
    let keys = env.execute_utility(Positions::at(p).random_keys(a));
    assert(keys.len() == 2);
    assert(keys.get(0) != keys.get(1));
    assert(env.view_public(Positions::at(p).position(keys.get(0))) + env.view_public(Positions::at(p).position(keys.get(1))) == 14);
}

// The key-and-counter key is rebuilt from a's keys alone (no note, no stored state).
#[test]
unconstrained fn keyed_id_rebuilt_from_keys() {
    let (env, p, a, _c) = setup();
    env.call_private(a, Positions::at(p).open_keyed(0, 3));
    env.call_private(a, Positions::at(p).open_keyed(1, 4));
    assert(env.view_public(Positions::at(p).position(env.execute_utility(Positions::at(p).keyed_key(a, 0)))) == 3);
    assert(env.view_public(Positions::at(p).position(env.execute_utility(Positions::at(p).keyed_key(a, 1)))) == 4);
    assert(env.view_public(Positions::at(p).position(env.execute_utility(Positions::at(p).keyed_key(a, 2)))) == 0);
}

// Someone handed a's nhk_app for this contract finds every keyed position by trying 0, 1, 2, ...
// and none of the note-held ones (their keys come from random ids, not from the key).
#[test]
unconstrained fn shared_nhk_links_keyed_positions_only() {
    let (env, p, a, _c) = setup();
    env.call_private(a, Positions::at(p).open_keyed(0, 3));
    env.call_private(a, Positions::at(p).open_keyed(1, 4));
    env.call_private(a, Positions::at(p).open_position(5));
    let nhk = env.execute_utility(Positions::at(p).shared_nhk_app(a));
    let mut found = 0;
    let mut total = 0;
    for n in 0..8 {
        let v = env.view_public(Positions::at(p).position(poseidon2_hash_with_separator([nhk, n as Field], SEP_KEYED)));
        if v > 0 { found += 1; total += v; }
    }
    assert(found == 2, "keyed positions found");
    assert(total == 7, "keyed total");
    // the note-held position (5) is not among them
    let rkey = env.execute_utility(Positions::at(p).random_keys(a)).get(0);
    assert(env.view_public(Positions::at(p).position(rkey)) == 5);
    for n in 0..8 {
        assert(poseidon2_hash_with_separator([nhk, n as Field], SEP_KEYED) != rkey);
    }
}
