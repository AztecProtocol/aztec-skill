// B16: a private-only contract: a private initializer and one private function that requires
// initialization (the default init check), no public functions.
use aztec::macros::aztec;

#[aztec]
pub contract PrivateOnly {
    use aztec::{macros::functions::{external, initializer, view}, protocol::address::AztecAddress};

    #[external("private")]
    #[initializer]
    fn constructor(owner: AztecAddress) {
        assert(!owner.is_zero(), "zero owner");
    }

    #[external("private")]
    #[view]
    fn ping() -> Field {
        42
    }
}
