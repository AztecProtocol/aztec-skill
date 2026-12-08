// B22: the smallest L2-to-L1 exit: a public function that sends `content` to an L1 portal.
use aztec::macros::aztec;

#[aztec]
pub contract ExitProbe {
    use aztec::{macros::functions::external, protocol::address::EthAddress};

    #[external("public")]
    fn exit(portal: EthAddress, content: Field) {
        self.context.message_portal(portal, content);
    }
}
