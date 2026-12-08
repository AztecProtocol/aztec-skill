// B20 probe: the spending-limit core of a private-only account (no public state). The entrypoint
// (a normal, non-static private function) reads and replaces the account's own "spent this window"
// note, takes the window from the anchor timestamp, and caps the transaction's expiry at the
// window's end, so a spend counted in a window must land inside it.
// Left out on purpose (not part of the claim): signature check, fee payment and executing the
// app payload. `entrypoint(amount)` stands for "execute a payload that moves `amount`".
use aztec::macros::aztec;

pub global WINDOW: u64 = 3600;
pub global LIMIT: u128 = 100;

pub mod spent_note {
    use aztec::{macros::notes::note, protocol::traits::{Deserialize, Packable, Serialize}};

    #[derive(Deserialize, Eq, Packable, Serialize)]
    #[note]
    pub struct SpentNote {
        pub window: u64,
        pub spent: u128,
    }
}

pub mod window {
    use aztec::context::PrivateContext;
    use crate::WINDOW;

    // Returns the anchor's window and caps the expiry at that window's end (exclusive end minus 1 s).
    pub fn current_window_capped(context: &mut PrivateContext) -> u64 {
        let w = context.get_anchor_block_header().timestamp() / WINDOW;
        context.set_expiration_timestamp((w + 1) * WINDOW - 1);
        w
    }
}

#[aztec]
pub contract LimitAccount {
    use aztec::{
        macros::{functions::external, storage::storage},
        messages::delivery::MessageDelivery,
        protocol::address::AztecAddress,
        state_vars::{Owned, PrivateMutable},
    };
    use crate::{LIMIT, spent_note::SpentNote, window::current_window_capped};

    #[storage]
    struct Storage<Context> {
        spent: Owned<PrivateMutable<SpentNote, Context>, Context>,
    }

    #[external("private")]
    fn entrypoint(amount: u128) {
        let w = current_window_capped(self.context);
        let me = self.address;
        self.storage.spent.at(me).initialize_or_replace(|old: Option<SpentNote>| {
            let so_far = if old.is_some() & (old.unwrap_unchecked().window == w) { old.unwrap_unchecked().spent } else { 0 };
            assert(so_far + amount <= LIMIT, "over the window limit");
            SpentNote { window: w, spent: so_far + amount }
        }).deliver(MessageDelivery::onchain_constrained());
    }

    #[external("utility")]
    unconstrained fn spent_view(owner: AztecAddress) -> SpentNote {
        self.storage.spent.at(owner).view_note()
    }
}
