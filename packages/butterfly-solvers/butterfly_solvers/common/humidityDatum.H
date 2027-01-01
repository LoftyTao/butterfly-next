// SPDX-License-Identifier: GPL-3.0-or-later
#ifndef butterfly_humidityDatum_H
#define butterfly_humidityDatum_H

#include "fvMatrices.H"
#include "volFields.H"
#include "surfaceFields.H"
#include "fixedValueFvPatchFields.H"
#include "mixedFvPatchFields.H"
#include "fvModels.H"
#include "fvConstraints.H"

namespace Foam
{

// For steady bounded convection, div(phi,c) - c*div(phi) is zero for a
// constant c. Diffusion is also invariant under translation. Subtract the
// inlet datum before assembly to avoid cancellation in nearly uniform w.
// The registered field always contains physical humidity, including for
// radiation, plant sources, and the porous solid boundary conditions.
class humidityDatum
{
    volScalarField& w_;
    autoPtr<volScalarField> difference_;
    scalar reference_;

public:
    explicit humidityDatum(volScalarField& w, const bool startHour = false)
    :
        w_(w),
        reference_(0)
    {
        const fvMesh& mesh = w.mesh();
        const word inlet = mesh.time().controlDict().lookupOrDefault<word>
        (
            "humidityReferencePatch", word::null
        );
        if (inlet.empty()) return;

        const ITstream& scheme = mesh.schemes().div("div(phi,w)");
        if
        (
            !mesh.schemes().steady()
         || !scheme.size() || !scheme[0].isWord() || scheme[0].wordToken() != "bounded"
         || fvModels::New(mesh).addsSupToField(w.name())
         || fvConstraints::New(mesh).constrainsField(w.name())
        )
        {
            FatalErrorInFunction
                << "humidityReferencePatch requires steady bounded transport "
                << "without external fvModels or fvConstraints on w"
                << exit(FatalError);
        }

        const label patch = mesh.boundaryMesh().findIndex(inlet);
        if (patch < 0 || !isA<fixedValueFvPatchScalarField>(w.boundaryField()[patch]))
        {
            FatalErrorInFunction << "Expected a fixed humidity inlet: "
                << inlet << exit(FatalError);
        }
        w_.correctBoundaryConditions();
        const scalarField& values = w_.boundaryField()[patch];
        reference_ = gMax(values);
        if (reference_ < 0 || gMin(values) != reference_)
        {
            FatalErrorInFunction << "Expected uniform nonnegative humidity at "
                << inlet << exit(FatalError);
        }
        if (reference_ == 0) return;

        // HAM solves a new steady air problem for each hour. Use the current
        // inlet as the initial guess only if the previous field is uniform.
        // Preserve every resolved gradient and assemble all sources below.
        if
        (
            startHour
         && gMin(w.primitiveField()) == gMax(w.primitiveField())
        )
        {
            w_.primitiveFieldRef() = reference_;
            w_.correctBoundaryConditions();
        }

        wordList types(w_.boundaryField().types());
        forAll(types, i)
        {
            const auto& b = w_.boundaryField()[i];
            if
            (
                b.coupled() || b.type() == "empty" || b.type() == "symmetry"
             || b.type() == "symmetryPlane" || b.type() == "slip"
             || b.type() == "zeroGradient"
            ) continue;
            // Freeze the physical patch coefficients for this one matrix.
            if (isA<mixedFvPatchScalarField>(b)) types[i] = "calculated";
            else if (isA<fixedValueFvPatchScalarField>(b)) types[i] = "fixedValue";
            else
            {
                FatalErrorInFunction << "Cannot translate humidity patch "
                    << b.patch().name() << " of type " << b.type() << exit(FatalError);
            }
        }

        // Reuse the w solver settings and convergence history without
        // replacing the physical w object in the mesh registry.
        difference_.reset
        (
            new volScalarField
            (
                IOobject
                (
                    w.name(), mesh.time().name(), mesh,
                    IOobject::NO_READ, IOobject::NO_WRITE, false
                ),
                mesh, dimensionedScalar(w.dimensions(), 0), types
            )
        );
        difference_().primitiveFieldRef() = w.primitiveField() - reference_;
        auto& patches = difference_().boundaryFieldRef();
        forAll(patches, i)
        {
            const auto& b = w.boundaryField()[i];
            if (types[i] == "fixedValue")
            {
                patches[i] == scalarField(b) - reference_;
            }
            else if (isA<mixedFvPatchScalarField>(b))
            {
                const auto& bc = refCast<const mixedFvPatchScalarField>(b);
                // The copy preserves the instantaneous inflow fraction and
                // normal gradient. Only the Dirichlet value needs a shift.
                patches.set(i, new mixedFvPatchScalarField(bc, difference_()));
                refCast<mixedFvPatchScalarField>(patches[i]).refValue() -= reference_;
            }
        }
        difference_().correctBoundaryConditions();
    }

    bool active() const { return difference_.valid(); }
    volScalarField& field() { return active() ? difference_() : w_; }

    void restore()
    {
        if (!active()) return;
        w_.primitiveFieldRef() = difference_().primitiveField() + reference_;
        w_.correctBoundaryConditions();
    }

    // Evaluate the unrelaxed original equation separately at the same iterate.
    void balance(const fvScalarMatrix& eqn, const surfaceScalarField& phi) const
    {
        scalar supply = 0;
        forAll(phi.boundaryField(), i)
        {
            const auto& flux = phi.boundaryField()[i];
            if (!flux.coupled())
            {
                supply += sum(max(-flux, scalar(0))*w_.boundaryField()[i]);
            }
        }
        reduce(supply, sumOp<scalar>());
        // Apply the full operator once, including the neighbour contribution
        // on processor faces. The result is per volume, so integrate |R|.
        const tmp<volScalarField> residual = eqn & w_;
        const scalarField& cells = residual().primitiveField();
        const scalarField& volumes = w_.mesh().V();
        scalar defect = 0;
        forAll(cells, i) defect += mag(cells[i])*volumes[i];
        reduce(defect, sumOp<scalar>());
        Info<< "w physical L1 defect / supply = "
            << defect/max(supply, scalar(1e-30)) << nl;
    }
};

}
#endif
