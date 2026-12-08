// B4 tests. The contract is deployed with secret 0, so the TXE registers no keys for it
// (txe_oracle_top_level_context.ts deploy: keys are added only when the secret is non-zero).
// Each hand-over is checked through env.call_private(from, ..), whose scope is only `from`,
// so a holder can move only if its own scope discovered the note.
use aztec::{protocol::address::AztecAddress, test::helpers::test_environment::{DeployOptions, TestEnvironment}};
use handover::Handover;

unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress, AztecAddress) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let c = env.create_light_account();
    let h = env.deploy_opts(DeployOptions::new().with_secret(0), "@handover/Handover").without_initializer();
    (env, h, a, b, c)
}

#[test]
unconstrained fn open_then_chain_of_handovers() {
    let (env, h, a, b, c) = setup();
    env.call_private(a, Handover::at(h).open(1, a));
    assert(env.execute_utility(Handover::at(h).holds(a, 1)));
    env.call_private(a, Handover::at(h).pass(1, b));
    assert(!env.execute_utility(Handover::at(h).holds(a, 1)));
    assert(env.execute_utility(Handover::at(h).holds(b, 1)));
    env.call_private(b, Handover::at(h).pass(1, c));
    env.call_private(c, Handover::at(h).pass(1, a));
    assert(env.execute_utility(Handover::at(h).holds(a, 1)));
}

#[test(should_fail_with = "duplicate nullifiers")]
unconstrained fn second_open_same_game_fails() {
    let (env, h, a, b, _c) = setup();
    env.call_private(a, Handover::at(h).open(1, a));
    env.call_private(b, Handover::at(h).open(1, b));
}

#[test]
unconstrained fn two_games_open_independently() {
    let (env, h, a, b, _c) = setup();
    env.call_private(a, Handover::at(h).open(1, a));
    env.call_private(a, Handover::at(h).open(2, b));
    env.call_private(b, Handover::at(h).pass(2, a));
}

#[test(should_fail_with = "caller does not hold this game")]
unconstrained fn non_holder_cannot_move() {
    let (env, h, a, b, c) = setup();
    env.call_private(a, Handover::at(h).open(1, a));
    env.call_private(c, Handover::at(h).pass(1, b));
}

#[test(should_fail_with = "caller does not hold this game")]
unconstrained fn old_holder_cannot_move_twice() {
    let (env, h, a, b, c) = setup();
    env.call_private(a, Handover::at(h).open(1, a));
    env.call_private(a, Handover::at(h).pass(1, b));
    env.call_private(a, Handover::at(h).pass(1, c));
}

// Control: shows the contract really has no keys in this environment. SinglePrivateMutable's
// initialisation nullifier needs the contract's nullifier hiding key, so this must fail.
#[test(should_fail_with = "Public keys not registered")]
unconstrained fn control_single_private_mutable_needs_contract_key() {
    let (env, h, a, _b, _c) = setup();
    env.call_private(a, Handover::at(h).init_single(a));
}
