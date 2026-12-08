// B31 probe: a blank contract, built three ways to see which artifacts carry `aztec_version`.
use aztec::macros::aztec;

#[aztec]
pub contract StampProbe {
    use aztec::macros::functions::external;

    #[external("private")]
    fn noop() {}
}
