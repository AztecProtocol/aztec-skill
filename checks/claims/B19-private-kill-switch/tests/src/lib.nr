// B19 tests: the private kill switch. TXE does not enforce expiry, so the cap is checked by reading
// the expiration timestamp the guard requests (finish().expiration_timestamp).
use aztec::{
    protocol::address::AztecAddress,
    test::helpers::test_environment::{PrivateContextOptions, TestEnvironment},
};
use kill_switch::{guard::assert_not_paused, KillSwitch, PAUSE_LAG};

unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let k = env.deploy("@kill_switch/KillSwitch").without_initializer();
    (env, a, k)
}

#[test]
unconstrained fn guarded_call_works_before_pause() {
    let (env, a, k) = setup();
    env.call_private(a, KillSwitch::at(k).guarded(1));
    env.call_private(a, KillSwitch::at(k).guarded(2));
}

#[test(should_fail_with = "Cannot prove nullifier non-inclusion")]
unconstrained fn guarded_call_anchored_after_pause_fails() {
    let (env, a, k) = setup();
    env.call_private(a, KillSwitch::at(k).guarded(1));
    env.call_private(a, KillSwitch::at(k).pause());
    env.call_private(a, KillSwitch::at(k).guarded(2));
}

#[test(should_fail_with = "duplicate nullifier")]
unconstrained fn pause_is_one_way_and_once() {
    let (env, a, k) = setup();
    env.call_private(a, KillSwitch::at(k).pause());
    env.call_private(a, KillSwitch::at(k).pause());
}

// The guard requests expiry at anchor timestamp + PAUSE_LAG.
#[test]
unconstrained fn guard_caps_expiry_at_anchor_plus_lag() {
    let (mut env, _a, k) = setup();
    env.mine_block_at(env.last_block_timestamp() + 100);
    let (anchor_ts, expiry) = env.private_context_at(k, |context| {
        assert_not_paused(context);
        let ts = context.get_anchor_block_header().timestamp();
        (ts, context.finish().expiration_timestamp)
    });
    assert(expiry == anchor_ts + PAUSE_LAG, "expiry is anchor + lag");
}

// A transaction anchored before the pause still passes the guard (the lag the cap bounds), and its
// requested expiry is that old anchor + PAUSE_LAG. The same check anchored after the pause fails.
#[test]
unconstrained fn anchor_before_pause_passes_guard_but_expires_at_old_anchor_plus_lag() {
    let (mut env, a, k) = setup();
    env.mine_block();
    let before = env.last_block_number();
    let before_ts = env.last_block_timestamp();
    env.mine_block_at(before_ts + 50);
    env.call_private(a, KillSwitch::at(k).pause());
    let expiry = env.private_context_opts(PrivateContextOptions::new().at_contract_address(k).at_anchor_block_number(before), |context| {
        assert_not_paused(context);
        context.finish().expiration_timestamp
    });
    assert(expiry == before_ts + PAUSE_LAG, "old anchor expiry");
}

#[test(should_fail_with = "Cannot prove nullifier non-inclusion")]
unconstrained fn same_guard_at_latest_anchor_after_pause_fails() {
    let (mut env, a, k) = setup();
    env.call_private(a, KillSwitch::at(k).pause());
    env.mine_block();
    env.private_context_at(k, |context| { assert_not_paused(context); });
}
