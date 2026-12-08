// B9 tests: proceeds held in the deal's escrow (aztec-standards v6.0.0 Token and Escrow).
// Calls that touch escrow-owned notes add the escrow as an additional scope, as a PXE holding the
// escrow's keys would. Both maker and taker hold the escrow's keys (the escrow is one account in the
// TXE key store). The escrow has no authwit entrypoint, so the token cannot move its notes for anyone
// but a direct call from the escrow, which nobody can make.
use aztec::{
    protocol::{address::AztecAddress, traits::ToField},
    test::helpers::{authwit::add_private_authwit_from_call, test_environment::{CallPrivateOptions, TestEnvironment}, txe_oracles, utils::ContractDeployment},
};
use escrow::Escrow;
use escrow_swap::EscrowSwap;
use token::Token;

global ESCROW_SECRET: Field = 0x5eed5eed;
global X: u128 = 100;
global Y: u128 = 50;

unconstrained fn deploy_token(env: &mut TestEnvironment, minter: AztecAddress) -> AztecAddress {
    env.deploy("@token_contract/Token").with_public_initializer(
        minter,
        Token::interface().constructor_with_minter("TestToken0000000000000000000000", "TT00000000000000000000000000000", 18, minter, AztecAddress::zero()),
    )
}

// Returns env, swap, escrow, token_x, token_y, maker, taker. Terms are open: X is in the escrow.
unconstrained fn setup() -> (TestEnvironment, AztecAddress, AztecAddress, AztecAddress, AztecAddress, AztecAddress, AztecAddress) {
    let mut env = TestEnvironment::new();
    let maker = env.create_contract_account();
    let taker = env.create_contract_account();
    let minter = env.create_light_account();
    let tx = deploy_token(&mut env, minter);
    let ty = deploy_token(&mut env, minter);
    let swap = env.deploy("@escrow_swap/EscrowSwap").without_initializer();
    let _ = txe_oracles::add_account(ESCROW_SECRET);
    let escrow = ContractDeployment { env, path: "@escrow_contract/Escrow", secret: ESCROW_SECRET, salt: swap.to_field(), immutables_hash: 0 }.without_initializer();
    env.call_private(minter, Token::at(tx).mint_to_private(maker, X));
    env.call_private(minter, Token::at(ty).mint_to_private(taker, Y));
    env.call_private(maker, Token::at(tx).transfer_private_to_private(maker, escrow, X, 0));
    env.call_private(maker, EscrowSwap::at(swap).open(escrow, tx, X, ty, Y));
    (env, swap, escrow, tx, ty, maker, taker)
}

unconstrained fn bal(env: TestEnvironment, token: AztecAddress, owner: AztecAddress) -> u128 {
    env.execute_utility(Token::at(token).balance_of_private(owner))
}

unconstrained fn fill(env: TestEnvironment, swap: AztecAddress, escrow: AztecAddress, ty: AztecAddress, taker: AztecAddress) {
    let nonce = 77;
    add_private_authwit_from_call(env, taker, swap, Token::at(ty).transfer_private_to_private(taker, escrow, Y, nonce));
    env.call_private_opts(taker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).fill(escrow, nonce));
}

#[test]
unconstrained fn fill_pays_escrow_then_maker_withdraws() {
    let (env, swap, escrow, tx, ty, maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    assert(bal(env, tx, taker) == X, "taker got X");
    assert(bal(env, ty, escrow) == Y, "Y held in escrow");
    assert(bal(env, ty, maker) == 0, "maker not paid yet");
    env.call_private_opts(maker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).claim_proceeds(escrow));
    assert(bal(env, ty, maker) == Y, "maker withdrew Y");
    assert(bal(env, ty, escrow) == 0, "escrow empty");
}

#[test(should_fail_with = "only the maker")]
unconstrained fn taker_cannot_claim_proceeds() {
    let (env, swap, escrow, _tx, ty, _maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    env.call_private_opts(taker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).claim_proceeds(escrow));
}

#[test(should_fail_with = "Not Authorized")]
unconstrained fn taker_cannot_call_escrow_withdraw_directly() {
    let (env, swap, escrow, _tx, ty, _maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    env.call_private_opts(taker, CallPrivateOptions::new().with_additional_scopes([escrow]), Escrow::at(escrow).withdraw(ty, Y, taker));
}

#[test(should_fail_with = "not found in the registered artifact for contract class")]
unconstrained fn taker_cannot_move_escrow_notes_through_the_token() {
    let (env, swap, escrow, _tx, ty, _maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    env.call_private_opts(taker, CallPrivateOptions::new().with_additional_scopes([escrow]), Token::at(ty).transfer_private_to_private(escrow, taker, Y, 0));
}

#[test(should_fail_with = "no proceeds")]
unconstrained fn maker_cannot_claim_twice() {
    let (env, swap, escrow, _tx, ty, maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    env.call_private_opts(maker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).claim_proceeds(escrow));
    env.call_private_opts(maker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).claim_proceeds(escrow));
}

#[test(should_fail_with = "no open terms")]
unconstrained fn cancel_after_fill_fails() {
    let (env, swap, escrow, _tx, ty, maker, taker) = setup();
    fill(env, swap, escrow, ty, taker);
    env.call_private_opts(maker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).cancel(escrow));
}

#[test]
unconstrained fn cancel_before_fill_returns_x() {
    let (env, swap, escrow, tx, _ty, maker, _taker) = setup();
    env.call_private_opts(maker, CallPrivateOptions::new().with_additional_scopes([escrow]), EscrowSwap::at(swap).cancel(escrow));
    assert(bal(env, tx, maker) == X);
}
