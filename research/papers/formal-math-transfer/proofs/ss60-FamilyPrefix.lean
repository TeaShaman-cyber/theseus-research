import Lean

namespace FamilyPrefix

-- Abstract character-list semantics; no assumption about unique delimiters.
theorem indexed_match {A : Type} (F : List A → Prop) (sep s : List A) :
    (∃ f, F f ∧ ∃ tail, s = f ++ sep ++ tail) ↔
    (∃ k : Nat, k ≤ s.length ∧ F (s.take k) ∧
      ∃ tail, s.drop k = sep ++ tail) := by
  constructor
  · rintro ⟨f, hf, t, rfl⟩
    rw [List.append_assoc]
    refine ⟨f.length, ?_, ?_, t, ?_⟩
    · simp
    · simpa only [List.take_left] using hf
    · exact List.drop_left
  · rintro ⟨k, _, hf, t, ht⟩
    refine ⟨s.take k, hf, t, ?_⟩
    rw [List.append_assoc, ← ht, List.take_append_drop]

#print axioms indexed_match

end FamilyPrefix
