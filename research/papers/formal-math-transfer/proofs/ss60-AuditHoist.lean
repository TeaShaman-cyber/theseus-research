import Lean

namespace AuditHoist

-- An audit is a predicate of the complete source state, not of output bytes.
-- Independent serializations remain independent outcomes.
theorem hoist_when_stable {State Output : Type}
    (audit : State → Prop) (s1 s2 : State) (a b : Output)
    (stable : s1 = s2) :
    (audit s1 ∧ audit s2 ∧ a = b) ↔ (audit s1 ∧ a = b) := by
  subst s2
  constructor
  · exact fun h => ⟨h.1, h.2.2⟩
  · exact fun h => ⟨h.1, h.1, h.2⟩

-- Equal accepted-set identity and equal bundle output need not prove the
-- source is unchanged: an independently untrusted blob may be corrupt.
structure ExampleState where
  membership : Nat
  blobValid : Bool
  deriving DecidableEq

theorem membership_and_output_insufficient :
    ∃ s1 s2 : ExampleState,
      s1.membership = s2.membership ∧
      s1.blobValid = true ∧ s2.blobValid = false := by
  exact ⟨⟨0, true⟩, ⟨0, false⟩, rfl, rfl, rfl⟩

#print axioms hoist_when_stable
#print axioms membership_and_output_insufficient

end AuditHoist
