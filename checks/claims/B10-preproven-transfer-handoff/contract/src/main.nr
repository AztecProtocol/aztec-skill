// B10 helper: one private function that caps the transaction's expiration at anchor + seconds,
// so the expiry control needs only a short time warp instead of the default 86,400 s lifetime.
use aztec::macros::aztec;

#[aztec]
pub contract ExpiryCap {
    use aztec::macros::functions::external;

    #[external("private")]
    fn cap(seconds: u64) {
        let anchor = self.context.get_anchor_block_header().timestamp();
        self.context.set_expiration_timestamp(anchor + seconds);
    }
}
