// B25: what one more app call costs, and whether proving cost steps at powers of two.
// work::<N> is N chained poseidon2 hashes (about 25.5 gates each on top of a ~5,019-gate empty private function).
// Modes: A is the common mode (600 hashes, ~20k gates); B and C are rare modes (1,200 hashes each, ~30k gates).
//   one_mode:    A only.
//   two_modes:   A or B, chosen by sel, in one function (both constrained).
//   three_modes: A, B or C in one function.
//   dispatch:    one entry point that makes a conditional self-call to one #[only_self] function per mode.
// sweep_N: one function of about N gates, to time proving either side of 2^15, 2^16 and 2^17.
mod work;
use aztec::macros::aztec;

#[aztec]
pub contract B25CallCost {
    use aztec::macros::functions::{external, only_self};
    use crate::work::work;

    #[external("private")]
    fn one_mode(x: Field) -> Field { work::<600>(x) }

    #[external("private")]
    fn two_modes(sel: u8, x: Field) -> Field {
        if sel == 0 { work::<600>(x) } else { work::<1200>(x + 1) }
    }

    #[external("private")]
    fn three_modes(sel: u8, x: Field) -> Field {
        if sel == 0 {
            work::<600>(x)
        } else if sel == 1 {
            work::<1200>(x + 1)
        } else {
            work::<1200>(x + 2)
        }
    }

    #[external("private")]
    fn dispatch(sel: u8, x: Field) -> Field {
        if sel == 0 {
            self.call_self.mode_a(x)
        } else if sel == 1 {
            self.call_self.mode_b(x)
        } else {
            self.call_self.mode_c(x)
        }
    }

    #[external("private")]
    #[only_self]
    fn mode_a(x: Field) -> Field { work::<600>(x) }

    #[external("private")]
    #[only_self]
    fn mode_b(x: Field) -> Field { work::<1200>(x + 1) }

    #[external("private")]
    #[only_self]
    fn mode_c(x: Field) -> Field { work::<1200>(x + 2) }

    // Sweep: hash counts chosen from the calibration (gates ~ 5,019 + 25.5 * N).
    #[external("private")]
    fn sweep_0(x: Field) -> Field { x }
    #[external("private")]
    fn sweep_30k(x: Field) -> Field { work::<980>(x) }
    #[external("private")]
    fn sweep_32k(x: Field) -> Field { work::<1080>(x) }
    #[external("private")]
    fn sweep_34k(x: Field) -> Field { work::<1140>(x) }
    #[external("private")]
    fn sweep_50k(x: Field) -> Field { work::<1764>(x) }
    #[external("private")]
    fn sweep_64k(x: Field) -> Field { work::<2330>(x) }
    #[external("private")]
    fn sweep_67k(x: Field) -> Field { work::<2430>(x) }
    #[external("private")]
    fn sweep_100k(x: Field) -> Field { work::<3725>(x) }
    #[external("private")]
    fn sweep_129k(x: Field) -> Field { work::<4860>(x) }
    #[external("private")]
    fn sweep_133k(x: Field) -> Field { work::<5020>(x) }
    #[external("private")]
    fn sweep_200k(x: Field) -> Field { work::<7650>(x) }
}
