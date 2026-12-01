mod names;
#[cfg(test)]
mod tests;

use syn::{
    ConstParam, ExprClosure, FieldPat, FieldValue, Ident, ImplItemFn, ItemFn, Macro, Member, PatIdent, Path, TypeParam,
    visit_mut::{self, VisitMut},
};

use names::{Namespace, is_short, pattern_name, replacement, signature_names};

#[derive(Default)]
pub struct RenameShortNames {
    bound: Vec<(String, &'static str, Namespace)>,
}

impl RenameShortNames {
    fn within(&mut self, names: Vec<(String, Namespace)>, visit: impl FnOnce(&mut Self)) {
        let depth = self.bound.len();
        for (name, namespace) in names.into_iter().filter(|(name, _)| is_short(name)) {
            let long = replacement(&name);
            self.bound.push((name, long, namespace));
        }
        visit(self);
        self.bound.truncate(depth);
    }

    fn long_name(&self, name: &str, namespaces: &[Namespace]) -> Option<&'static str> {
        self.bound
            .iter()
            .rev()
            .find(|(short, _, namespace)| short == name && namespaces.contains(namespace))
            .map(|(_, long, _)| *long)
    }

    // A renamed binding must not capture or shadow a name that the scope already uses in the same namespace.
    fn rename(&self, ident: &mut Ident, namespaces: &[Namespace]) {
        let name = ident.to_string();
        if self
            .bound
            .iter()
            .any(|(_, long, namespace)| *long == name && namespaces.contains(namespace))
        {
            panic!("Renaming a single-letter name to {name} would collide with the existing {name}.");
        }
        if let Some(long) = self.long_name(&name, namespaces) {
            *ident = Ident::new(long, ident.span());
        }
    }

    fn declare(&self, ident: &mut Ident, namespace: Namespace) {
        self.rename(ident, &[namespace]);
        let name = ident.to_string();
        assert!(
            !is_short(&name),
            "Typify emitted the single-letter binding {name} outside a function or closure signature."
        );
    }

    fn refuse_shorthand(&self, member: &Member) {
        if let Member::Named(ident) = member
            && self.long_name(&ident.to_string(), &[Namespace::Value]).is_some()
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
        let names = closure
            .inputs
            .iter()
            .filter_map(|input| pattern_name(input).map(|name| (name, Namespace::Value)))
            .collect();
        self.within(names, |visitor| visit_mut::visit_expr_closure_mut(visitor, closure));
    }

    fn visit_type_param_mut(&mut self, parameter: &mut TypeParam) {
        self.declare(&mut parameter.ident, Namespace::Type);
        visit_mut::visit_type_param_mut(self, parameter);
    }

    fn visit_const_param_mut(&mut self, parameter: &mut ConstParam) {
        self.declare(&mut parameter.ident, Namespace::Value);
        visit_mut::visit_const_param_mut(self, parameter);
    }

    fn visit_pat_ident_mut(&mut self, binding: &mut PatIdent) {
        self.declare(&mut binding.ident, Namespace::Value);
        visit_mut::visit_pat_ident_mut(self, binding);
    }

    // Only a path's first segment can name a binding, so `Self::D` stays a variant. A longer path starts with a type
    // or module, so `f::Thing` keeps its name while `D::Error` follows the renamed type parameter.
    fn visit_path_mut(&mut self, path: &mut Path) {
        let namespaces: &[Namespace] = if path.segments.len() == 1 {
            &[Namespace::Type, Namespace::Value]
        } else {
            &[Namespace::Type]
        };
        if path.leading_colon.is_none()
            && let Some(first) = path.segments.first_mut()
        {
            self.rename(&mut first.ident, namespaces);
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
