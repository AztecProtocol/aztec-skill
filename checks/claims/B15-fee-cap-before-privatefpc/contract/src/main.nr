// B15 probe: an app contract in front of the PrivateFPC (the app as depositor and gatekeeper, skill
// §10.9) that caps the fee before calling pay_fee. The cap check reads the transaction's own gas
// settings: gas_limits.compute_fee(max_fees_per_gas), which is the amount pay_fee takes from the
// app's PrivateFPC balance (fpc_lib::get_max_gas_cost uses the same formula in u128).
// fund(): claims an L1 deposit bound to this contract into its PrivateFPC balance (msg_sender = app).
// sponsor(): cap check, then pay_fee. sponsor_uncapped(): control, pay_fee with no check.
use aztec::macros::aztec;

#[aztec]
pub contract CappedSponsor {
    use aztec::{macros::functions::{allow_phase_change, external}, protocol::address::AztecAddress};
    use fpc_lib::get_max_gas_cost;
    use private_contract::PrivateFPC;

    // 0.05 Fee Juice (18 decimals).
    global CAP: u128 = 50_000_000_000_000_000;

    #[external("private")]
    fn fund(fpc: AztecAddress, amount: u128, salt: Field, leaf_index: Field) {
        self.call(PrivateFPC::at(fpc).mint(amount, salt, leaf_index));
    }

    #[external("private")]
    #[allow_phase_change]
    fn sponsor(fpc: AztecAddress) {
        let gs = self.context.gas_settings();
        let fee = gs.gas_limits.compute_fee(gs.max_fees_per_gas);
        // compute_fee returns a Field; compare as Fields (a cast to u128 would drop high bits).
        assert(!(CAP as Field).lt(fee), "fee above cap");
        self.call(PrivateFPC::at(fpc).pay_fee());
    }

    #[external("private")]
    #[allow_phase_change]
    fn sponsor_uncapped(fpc: AztecAddress) {
        self.call(PrivateFPC::at(fpc).pay_fee());
    }

    // [compute_fee, get_max_gas_cost] for the transaction's gas settings.
    #[external("private")]
    fn declared_fee() -> [Field; 2] {
        let gs = self.context.gas_settings();
        [gs.gas_limits.compute_fee(gs.max_fees_per_gas), get_max_gas_cost(self.context) as Field]
    }
}
