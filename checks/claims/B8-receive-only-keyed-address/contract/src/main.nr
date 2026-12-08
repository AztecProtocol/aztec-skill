// B8 (and B9) probe: a keyed, initializerless "receive-only" escrow. The payee derives an instance
// from a secret (its keys) and registers it in its own PXE; payers send ordinary token transfers to
// its address. Only a PXE holding the escrow's keys can spend the escrow's notes (the token needs
// the escrow's nullifier key), so sweep() has no owner check in this test contract.
// Test contract only: a real one would bind the sweep destination (for example in the instance's
// immutables) rather than accept any `to`.
use aztec::macros::aztec;

#[aztec]
pub contract ReceiveEscrow {
    use aztec::{macros::functions::external, protocol::address::AztecAddress};
    use token::Token;

    #[external("private")]
    fn sweep(token: AztecAddress, amount: u128, to: AztecAddress) {
        self.call(Token::at(token).transfer(to, amount));
    }
}
