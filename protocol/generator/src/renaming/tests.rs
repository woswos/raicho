use super::RenameShortNames;
use syn::visit_mut::VisitMut;

// Line wrapping depends on the new name lengths, so the comparison ignores whitespace.
fn renamed(mut syntax: syn::File) -> String {
    RenameShortNames::default().visit_file_mut(&mut syntax);
    prettyplease::unparse(&syntax)
        .chars()
        .filter(|character| !character.is_whitespace())
        .collect()
}

#[test]
fn single_letter_parameters_and_their_uses_get_full_names() {
    let source = renamed(syn::parse_quote! {
        impl Kind {
            fn deserialize<D>(deserializer: D) -> Result<Self, D::Error>
            where
                D: ::serde::Deserializer<'de>,
            {
                check(Self::D);
                parse(deserializer).map_err(|e: Failure| <D::Error as Custom>::custom(e.to_string()))
            }
            fn fmt(&self, f: &mut Formatter<'_>) -> Result {
                match self {
                    Self::D => f.write_str("d"),
                }
            }
        }
    });
    for expected in [
        "fndeserialize<Deserializer>(deserializer:Deserializer",
        "Deserializer:::serde::Deserializer<'de>",
        "|error:Failure|<Deserializer::ErrorasCustom>::custom(error.to_string()",
        "fnfmt(&self,formatter:&mutFormatter<'_>)",
        "check(Self::D);",
        "Self::D=>formatter.write_str(\"d\")",
    ] {
        assert!(source.contains(expected), "{expected} is missing from {source}");
    }
}

#[test]
#[should_panic(expected = "single-letter name T")]
fn an_unknown_single_letter_parameter_stops_generation() {
    renamed(syn::parse_quote! {
        fn identity<T>(value: T) -> T { value }
    });
}

#[test]
#[should_panic(expected = "not a plain function or closure parameter")]
fn a_single_letter_binding_outside_a_signature_stops_generation() {
    renamed(syn::parse_quote! {
        fn answer() -> u32 { let e = 42; e }
    });
}

#[test]
#[should_panic(expected = "would collide with the existing error")]
fn a_rename_that_would_shadow_a_name_stops_generation() {
    renamed(syn::parse_quote! {
        fn convert(value: u32) -> u32 { check(value).map_err(|e| { let error = 1; e + error }) }
    });
}

#[test]
fn a_module_path_with_a_replacement_name_is_no_collision() {
    let source = renamed(syn::parse_quote! {
        fn convert(value: u32) -> u32 { check(value).map_err(|e| error::to_message(e)) }
    });
    assert!(source.contains("|error|error::to_message(error)"), "{source}");
}

#[test]
fn a_value_parameter_leaves_a_module_path_of_the_same_name() {
    let source = renamed(syn::parse_quote! {
        impl Kind {
            fn fmt(&self, f: &mut Formatter<'_>) -> Result { f::helper(); f.write_str("kind") }
        }
    });
    assert!(source.contains("f::helper();formatter.write_str"), "{source}");
}

#[test]
#[should_panic(expected = "would collide with the existing Deserializer")]
fn a_type_parameter_rename_that_would_shadow_a_type_path_stops_generation() {
    renamed(syn::parse_quote! {
        fn deserialize<D>(deserializer: D) -> Deserializer::Output { deserializer }
    });
}

#[test]
#[should_panic(expected = "not a plain function or closure parameter")]
fn a_single_letter_const_parameter_stops_generation() {
    renamed(syn::parse_quote! {
        struct Buffer<const N: usize>;
    });
}

#[test]
#[should_panic(expected = "cannot rewrite a macro")]
fn a_macro_inside_a_renamed_function_stops_generation() {
    renamed(syn::parse_quote! {
        impl Kind {
            fn fmt(&self, f: &mut Formatter<'_>) -> Result { write!(f, "kind") }
        }
    });
}

#[test]
#[should_panic(expected = "cannot rewrite the field shorthand e")]
fn field_shorthand_of_a_renamed_binding_stops_generation() {
    renamed(syn::parse_quote! {
        fn wrap(value: u32) -> Wrapper { check(value).map_err(|e| Wrapper { e }) }
    });
}
