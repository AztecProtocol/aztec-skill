// Smallest forwarder: one PublicImmutable (the operator allowed to call), one public method.
// Used by tools/fee-estimate to measure the gas of deploying and calling a tiny public-only contract.
use aztec::macros::aztec;

#[aztec]
pub contract ForwarderSmall {
    use aztec::{
        macros::{functions::{external, initializer}, storage::storage},
        protocol::address::AztecAddress,
        state_vars::PublicImmutable,
    };
    use token::Token;

    #[storage]
    struct Storage<Context> {
        operator: PublicImmutable<AztecAddress, Context>,
    }

    #[external("public")]
    #[initializer]
    fn constructor(operator: AztecAddress) {
        self.storage.operator.initialize(operator);
    }

    // Caller check, then move `amount` of `token` from this contract's public balance to `to`.
    #[external("public")]
    fn forward(token: AztecAddress, to: AztecAddress, amount: u128) {
        assert(self.msg_sender() == self.storage.operator.read(), "not operator");
        let _ = self.call(Token::at(token).transfer_in_public(self.address, to, amount, 0));
    }
}
