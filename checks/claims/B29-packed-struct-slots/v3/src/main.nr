// B29 probe, version 3: where do public state variables after a packed struct start?
// Pair = { a, b, c } (all Field); Small = three small fields (u8, u8, bool, u8).
// Compare the storage layout in target/layout_v2-LayoutV2.json and target/layout_v3-LayoutV3.json.
use aztec::macros::aztec;

pub mod types {
    use aztec::protocol::traits::{Deserialize, Packable, Serialize};

    #[derive(Deserialize, Eq, Packable, Serialize)]
    pub struct Pair {
        pub a: Field,
        pub b: Field,
        pub c: Field,
    }

    #[derive(Deserialize, Eq, Packable, Serialize)]
    pub struct Small {
        pub x: u8,
        pub y: u8,
        pub z: bool,
        pub w: u8,
    }
}

#[aztec]
pub contract LayoutV3 {
    use aztec::{macros::{functions::external, storage::storage}, state_vars::{PublicImmutable, PublicMutable}};
    use crate::types::{Pair, Small};

    #[storage]
    struct Storage<Context> {
        first: PublicMutable<Field, Context>,
        pair: PublicMutable<Pair, Context>,
        after_pair: PublicMutable<Field, Context>,
        pair_imm: PublicImmutable<Pair, Context>,
        after_pair_imm: PublicMutable<Field, Context>,
        small: PublicMutable<Small, Context>,
        after_small: PublicMutable<Field, Context>,
    }

    #[external("public")]
    fn set_after(v: Field) {
        self.storage.after_pair.write(v);
    }
}
