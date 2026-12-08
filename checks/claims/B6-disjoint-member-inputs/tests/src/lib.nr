// B6 tests (TXE): member-selected inputs from a shared group set. The group g is an account whose
// keys members use: each member's call adds g as an additional scope, as a member's PXE that holds
// g's keys would. TXE mines each call at once, so concurrency itself is tested on a local network
// (check.mjs); here the selection rule is checked.
use aztec::{protocol::address::AztecAddress, test::helpers::test_environment::{CallPrivateOptions, TestEnvironment}};
use group_purse::GroupPurse;

unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress, AztecAddress, AztecAddress) {
    let mut env = TestEnvironment::new();
    let g = env.create_light_account();
    let a = env.create_light_account();
    let b = env.create_light_account();
    let c = env.create_light_account();
    let p = env.deploy("@group_purse/GroupPurse").without_initializer();
    env.call_private(a, GroupPurse::at(p).deposit(g, a, 10));
    env.call_private(a, GroupPurse::at(p).deposit(g, a, 9));
    env.call_private(a, GroupPurse::at(p).deposit(g, b, 8));
    env.call_private(a, GroupPurse::at(p).deposit(g, b, 7));
    (env, p, g, a, b, c)
}

#[test]
unconstrained fn each_member_spends_only_own_notes() {
    let (env, p, g, a, b, _c) = setup();
    env.call_private_opts(a, CallPrivateOptions::new().with_additional_scopes([g]), GroupPurse::at(p).spend_mine(g, 4));
    env.call_private_opts(b, CallPrivateOptions::new().with_additional_scopes([g]), GroupPurse::at(p).spend_mine(g, 3));
    assert(env.execute_utility(GroupPurse::at(p).sub_balance(g, a)) == 15);
    assert(env.execute_utility(GroupPurse::at(p).sub_balance(g, b)) == 12);
}

// b's largest own note is 8: a spend of 9 fails although a's 10 sits in the same set.
#[test(should_fail_with = "note too small")]
unconstrained fn member_never_takes_another_members_note() {
    let (env, p, g, _a, b, _c) = setup();
    env.call_private_opts(b, CallPrivateOptions::new().with_additional_scopes([g]), GroupPurse::at(p).spend_mine(g, 9));
}

// Control: spend_any by b takes a's 10 (the group's largest).
#[test]
unconstrained fn control_spend_any_takes_largest_of_group() {
    let (env, p, g, a, b, _c) = setup();
    env.call_private_opts(b, CallPrivateOptions::new().with_additional_scopes([g]), GroupPurse::at(p).spend_any(g, 9));
    assert(env.execute_utility(GroupPurse::at(p).sub_balance(g, a)) == 9);
    assert(env.execute_utility(GroupPurse::at(p).sub_balance(g, b)) == 16);
}

#[test(should_fail_with = "no note assigned to caller")]
unconstrained fn account_with_no_assigned_notes_cannot_spend() {
    let (env, p, g, _a, _b, c) = setup();
    env.call_private_opts(c, CallPrivateOptions::new().with_additional_scopes([g]), GroupPurse::at(p).spend_mine(g, 1));
}
