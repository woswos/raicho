mod names;
#[cfg(test)]
mod tests;

use syn::{
    ConstParam, ExprClosure, FieldPat, FieldValue, Ident, ImplItemFn, ItemFn, Macro, Member, PatIdent, Path, TypeParam,
    visit_mut::{self, VisitMut},
};

use names::{is_short, pattern_name, replacement, signature_names};

#[derive(Default)]
pub struct RenameShortNames {
    bound: Vec<(String, &'static str)>,
}

impl RenameShortNames {
    fn within(&mut self, names: Vec<String>, visit: impl FnOnce(&mut Self)) {
        let depth = self.bound.len();
        for name in names.into_iter().filter(|name| is_short(name)) {
            let long = replacement(&name);
            self.bound.push((name, long));
        }
        visit(self);
        self.bound.truncate(depth);
    }

    fn long_name(&self, name: &str) -> Option<&'static str> {
        self.bound
            .iter()
            .rev()
            .find(|(short, _)| short == name)
            .map(|(_, long)| *long)
    }

    // A renamed binding must not capture or shadow a value that the scope already uses. Only a binding or a
    // one-segment path names a value, so `error::Kind` stays a module path.
    fn rename(&self, ident: &mut Ident, names_value: bool) {
        let name = ident.to_string();
        if names_value && self.bound.iter().any(|(_, long)| *long == name) {
            panic!("Renaming a single-letter name to {name} would collide with the existing {name}.");
        }
        if let Some(long) = self.long_name(&name) {
            *ident = Ident::new(long, ident.span());
        }
    }

    fn declare(&self, ident: &mut Ident) {
        self.rename(ident, true);
        let name = ident.to_string();
        assert!(
            !is_short(&name),
            "Typify emitted the single-letter binding {name} outside a function or closure signature."
        );
    }

    fn refuse_shorthand(&self, member: &Member) {
        if let Member::Named(ident) = member
            && self.long_name(&ident.to_string()).is_some()
        {
            panic!("The rename pass cannot rewrite the field shorthand {ident}.");
        }
    }
}

impl VisitMut for RenameShortNames {
    fn visit_impl_item_fn_mut(&mut self, function: &mut ImplItemFn) {
        self.within(signature_names(&function.sig), |visitor| {
            visit_mut::visit_impl_item_fn_mut(visitor, function);
        });
    }

    fn visit_item_fn_mut(&mut self, function: &mut ItemFn) {
        self.within(signature_names(&function.sig), |visitor| {
            visit_mut::visit_item_fn_mut(visitor, function);
        });
    }

    fn visit_expr_closure_mut(&mut self, closure: &mut ExprClosure) {
        let names = closure.inputs.iter().filter_map(pattern_name).collect();
        self.within(names, |visitor| visit_mut::visit_expr_closure_mut(visitor, closure));
    }

    fn visit_type_param_mut(&mut self, parameter: &mut TypeParam) {
        self.declare(&mut parameter.ident);
        visit_mut::visit_type_param_mut(self, parameter);
    }

    fn visit_const_param_mut(&mut self, parameter: &mut ConstParam) {
        self.declare(&mut parameter.ident);
        visit_mut::visit_const_param_mut(self, parameter);
    }

    fn visit_pat_ident_mut(&mut self, binding: &mut PatIdent) {
        self.declare(&mut binding.ident);
        visit_mut::visit_pat_ident_mut(self, binding);
    }

    // Only a path's first segment can name a local binding, so `Self::D` stays a variant.
    fn visit_path_mut(&mut self, path: &mut Path) {
        let single = path.segments.len() == 1;
        if path.leading_colon.is_none()
            && let Some(first) = path.segments.first_mut()
        {
            self.rename(&mut first.ident, single);
        }
        visit_mut::visit_path_mut(self, path);
    }

    // Macro arguments are unparsed tokens, so a renamed binding inside one would keep its old name.
    fn visit_macro_mut(&mut self, invocation: &mut Macro) {
        assert!(
            self.bound.is_empty(),
            "The rename pass cannot rewrite a macro inside a function with single-letter parameters."
        );
        visit_mut::visit_macro_mut(self, invocation);
    }

    fn visit_field_value_mut(&mut self, field: &mut FieldValue) {
        if field.colon_token.is_none() {
            self.refuse_shorthand(&field.member);
        }
        visit_mut::visit_field_value_mut(self, field);
    }

    fn visit_field_pat_mut(&mut self, field: &mut FieldPat) {
        if field.colon_token.is_none() {
            self.refuse_shorthand(&field.member);
        }
        visit_mut::visit_field_pat_mut(self, field);
    }
}
