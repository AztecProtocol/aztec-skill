// B15 tests (TXE): the cap check sees the gas settings a caller declares. TXE cannot run
// set_as_fee_payer and the app has no PrivateFPC balance here, so a call below the cap passes the
// check and then fails inside pay_fee; a call above the cap fails at the check. The full flow
// (funded app, fee payer the PrivateFPC) runs on a local network in check.mjs.
use aztec::{
    protocol::abis::{gas::Gas, gas_fees::GasFees},
    test::helpers::test_environment::{CallPrivateOptions, TestEnvironment},
};
use capped_sponsor::CappedSponsor;

unconstrained fn setup() -> (TestEnvironment, aztec::protocol::address::AztecAddress, aztec::protocol::address::AztecAddress, aztec::protocol::address::AztecAddress) {
    let mut env = TestEnvironment::new();
    let a = env.create_light_account();
    let app = env.deploy("@capped_sponsor/CappedSponsor").without_initializer();
    let fpc = env.deploy("@private_contract/PrivateFPC").without_initializer();
    (env, a, app, fpc)
}

// 50,000 DA and 1,000,000 L2 gas at 2e10 per DA gas and 2.9e10 per L2 gas: 3e16, below the 5e16 cap.
global LOW_FEES: GasFees = GasFees { fee_per_da_gas: 20_000_000_000, fee_per_l2_gas: 29_000_000_000 };
// Same limits at 4x the fees: 1.2e17, above the cap.
global HIGH_FEES: GasFees = GasFees { fee_per_da_gas: 80_000_000_000, fee_per_l2_gas: 116_000_000_000 };
global LIMITS: Gas = Gas { da_gas: 50_000, l2_gas: 1_000_000 };

#[test]
unconstrained fn quote_sees_declared_gas_settings() {
    let (env, a, app, _fpc) = setup();
    let q = env.call_private_opts(a, CallPrivateOptions::new().with_gas_limits(LIMITS).with_max_fees_per_gas(LOW_FEES), CappedSponsor::at(app).declared_fee());
    assert(q[0] == 30_000_000_000_000_000, "compute_fee");
    assert(q[1] == q[0], "same as the PrivateFPC's get_max_gas_cost");
    let h = env.call_private_opts(a, CallPrivateOptions::new().with_gas_limits(LIMITS).with_max_fees_per_gas(HIGH_FEES), CappedSponsor::at(app).declared_fee());
    assert(h[0] == 120_000_000_000_000_000);
}

#[test(should_fail_with = "fee above cap")]
unconstrained fn above_cap_fails_at_the_check() {
    let (env, a, app, fpc) = setup();
    env.call_private_opts(a, CallPrivateOptions::new().with_gas_limits(LIMITS).with_max_fees_per_gas(HIGH_FEES), CappedSponsor::at(app).sponsor(fpc));
}

// Below the cap the check passes and execution reaches pay_fee, which fails there (no balance).
#[test(should_fail_with = "Balance too low")]
unconstrained fn below_cap_passes_the_check_and_reaches_pay_fee() {
    let (env, a, app, fpc) = setup();
    env.call_private_opts(a, CallPrivateOptions::new().with_gas_limits(LIMITS).with_max_fees_per_gas(LOW_FEES), CappedSponsor::at(app).sponsor(fpc));
}

// Control: the uncapped sponsor reaches pay_fee even with the high fees.
#[test(should_fail_with = "Balance too low")]
unconstrained fn uncapped_control_reaches_pay_fee_with_high_fees() {
    let (env, a, app, fpc) = setup();
    env.call_private_opts(a, CallPrivateOptions::new().with_gas_limits(LIMITS).with_max_fees_per_gas(HIGH_FEES), CappedSponsor::at(app).sponsor_uncapped(fpc));
}
