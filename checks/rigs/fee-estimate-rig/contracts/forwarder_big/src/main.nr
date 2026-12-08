// Larger forwarder: two PublicImmutables (operator and token), a forward method and a refund method.
// Used by tools/fee-estimate to measure how much a slightly larger public bytecode changes deployment gas.
use aztec::macros::aztec;

#[aztec]
pub contract ForwarderBig {
    use aztec::{
        macros::{functions::{external, initializer}, storage::storage},
        protocol::address::AztecAddress,
        state_vars::PublicImmutable,
    };
    use token::Token;

    #[storage]
    struct Storage<Context> {
        operator: PublicImmutable<AztecAddress, Context>,
        token: PublicImmutable<AztecAddress, Context>,
    }

    #[external("public")]
    #[initializer]
    fn constructor(operator: AztecAddress, token: AztecAddress) {
        self.storage.operator.initialize(operator);
        self.storage.token.initialize(token);
    }

    #[external("public")]
    fn forward(to: AztecAddress, amount: u128) {
        assert(self.msg_sender() == self.storage.operator.read(), "not operator");
        let token = self.storage.token.read();
        let _ = self.call(Token::at(token).transfer_in_public(self.address, to, amount, 0));
    }

    // Send `amount` back to `refund_to`, operator only.
    #[external("public")]
    fn refund(refund_to: AztecAddress, amount: u128) {
        assert(self.msg_sender() == self.storage.operator.read(), "not operator");
        let token = self.storage.token.read();
        let _ = self.call(Token::at(token).transfer_in_public(self.address, refund_to, amount, 0));
    }
}
