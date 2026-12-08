// B6 probe: a group address whose keys every member holds owns one PrivateSet of MemberNotes.
// Each note names the member it is assigned to. spend_mine() pops only notes whose member field is
// the caller (largest first), so two members' spends never share an input. spend_any() is the
// control: it pops the largest note of the group whoever it is assigned to, as a shared balance does.
// Both return change to the caller's own sub-balance. Test contract only: no membership list.
use aztec::macros::aztec;

pub mod member_note {
    use aztec::{macros::notes::note, protocol::{address::AztecAddress, traits::{Deserialize, Packable, Serialize}}};

    #[derive(Deserialize, Eq, Packable, Serialize)]
    #[note]
    pub struct MemberNote {
        pub member: AztecAddress,
        pub value: u128,
    }
}

#[aztec]
pub contract GroupPurse {
    use aztec::{
        macros::{functions::external, storage::storage},
        messages::delivery::MessageDelivery,
        note::{note_getter_options::{NoteGetterOptions, SortOrder}, note_interface::NoteProperties, note_viewer_options::NoteViewerOptions},
        protocol::address::AztecAddress,
        state_vars::{Owned, PrivateSet},
        utils::comparison::Comparator,
    };
    use crate::member_note::MemberNote;

    #[storage]
    struct Storage<Context> {
        purse: Owned<PrivateSet<MemberNote, Context>, Context>,
    }

    #[external("private")]
    fn deposit(group: AztecAddress, member: AztecAddress, value: u128) {
        self.storage.purse.at(group).insert(MemberNote { member, value }).deliver(MessageDelivery::onchain_unconstrained());
    }

    #[external("private")]
    fn spend_mine(group: AztecAddress, value: u128) {
        let me = self.msg_sender();
        let popped = self.storage.purse.at(group).pop_notes(NoteGetterOptions::new()
            .select(MemberNote::properties().member, Comparator.EQ, me)
            .sort(MemberNote::properties().value, SortOrder.DESC)
            .set_limit(1));
        assert(popped.len() == 1, "no note assigned to caller");
        let note = popped.get(0);
        assert(note.value >= value, "note too small");
        self.storage.purse.at(group).insert(MemberNote { member: me, value: note.value - value }).deliver(MessageDelivery::onchain_unconstrained());
    }

    #[external("private")]
    fn spend_any(group: AztecAddress, value: u128) {
        let me = self.msg_sender();
        let popped = self.storage.purse.at(group).pop_notes(NoteGetterOptions::new()
            .sort(MemberNote::properties().value, SortOrder.DESC)
            .set_limit(1));
        assert(popped.len() == 1, "group has no notes");
        let note = popped.get(0);
        assert(note.value >= value, "note too small");
        self.storage.purse.at(group).insert(MemberNote { member: me, value: note.value - value }).deliver(MessageDelivery::onchain_unconstrained());
    }

    // Sum of the notes assigned to `member` in the group's set, as the caller's PXE sees them.
    #[external("utility")]
    unconstrained fn sub_balance(group: AztecAddress, member: AztecAddress) -> u128 {
        let notes = self.storage.purse.at(group).view_notes(NoteViewerOptions::new()
            .select(MemberNote::properties().member, Comparator.EQ, member));
        let mut total = 0;
        for i in 0..notes.len() {
            total += notes.get(i).value;
        }
        total
    }
}
