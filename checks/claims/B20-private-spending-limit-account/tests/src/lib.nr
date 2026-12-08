// B20 tests: private window limit. The account is deployed with keys (secret non-zero) and calls its
// own entrypoint (from = the account), so its scope holds its own keys.
use aztec::{protocol::address::AztecAddress, test::helpers::test_environment::{DeployOptions, TestEnvironment}};
use limit_account::{LimitAccount, WINDOW, window::current_window_capped};

unconstrained fn setup() -> (TestEnvironment, AztecAddress) {
    let mut env = TestEnvironment::new();
    let acct = env.deploy_opts(DeployOptions::new().with_secret(0xabc123), "@limit_account/LimitAccount").without_initializer();
    // start just after a window boundary
    let t = env.last_block_timestamp();
    env.mine_block_at((t / WINDOW + 1) * WINDOW + 5);
    (env, acct)
}

#[test]
unconstrained fn two_sends_up_to_the_limit_pass() {
    let (env, acct) = setup();
    env.call_private(acct, LimitAccount::at(acct).entrypoint(60));
    env.call_private(acct, LimitAccount::at(acct).entrypoint(40));
    assert(env.execute_utility(LimitAccount::at(acct).spent_view(acct)).spent == 100);
}

#[test(should_fail_with = "over the window limit")]
unconstrained fn third_send_over_the_limit_fails() {
    let (env, acct) = setup();
    env.call_private(acct, LimitAccount::at(acct).entrypoint(60));
    env.call_private(acct, LimitAccount::at(acct).entrypoint(40));
    env.call_private(acct, LimitAccount::at(acct).entrypoint(1));
}

#[test]
unconstrained fn next_window_resets() {
    let (mut env, acct) = setup();
    env.call_private(acct, LimitAccount::at(acct).entrypoint(60));
    env.call_private(acct, LimitAccount::at(acct).entrypoint(40));
    env.mine_block_at(env.last_block_timestamp() + WINDOW);
    env.call_private(acct, LimitAccount::at(acct).entrypoint(100));
    assert(env.execute_utility(LimitAccount::at(acct).spent_view(acct)).spent == 100);
}

// Control: inside the same window time passing does not reset.
#[test(should_fail_with = "over the window limit")]
unconstrained fn later_in_same_window_does_not_reset() {
    let (mut env, acct) = setup();
    env.call_private(acct, LimitAccount::at(acct).entrypoint(100));
    env.mine_block_at(env.last_block_timestamp() + WINDOW / 2);
    env.call_private(acct, LimitAccount::at(acct).entrypoint(1));
}

#[test(should_fail_with = "over the window limit")]
unconstrained fn single_send_over_limit_fails() {
    let (env, acct) = setup();
    env.call_private(acct, LimitAccount::at(acct).entrypoint(101));
}

// The requested expiry is the end of the anchor's window, well below the default 24 h cap.
#[test]
unconstrained fn expiry_capped_at_window_end() {
    let (env, acct) = setup();
    let (ts, expiry) = env.private_context_at(acct, |context| {
        let _ = current_window_capped(context);
        let ts = context.get_anchor_block_header().timestamp();
        (ts, context.finish().expiration_timestamp)
    });
    assert(expiry == (ts / WINDOW + 1) * WINDOW - 1, "window end");
    assert(expiry < ts + WINDOW, "inside one window");
}
