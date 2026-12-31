/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           | Copyright (C) 2022-2024 OpenFOAM Foundation
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of OpenFOAM.

    OpenFOAM is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    OpenFOAM is distributed in the hope that it will be useful, but WITHOUT
    ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
    FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License
    for more details.

    You should have received a copy of the GNU General Public License
    along with OpenFOAM.  If not, see <http://www.gnu.org/licenses/>.

\*---------------------------------------------------------------------------*/

#include "multicomponentFluid.H"
#include "fvcDdt.H"

// * * * * * * * * * * * * * * Member Functions  * * * * * * * * * * * * * * //

#include "addToRunTimeSelectionTable.H"
#include "fvmDiv.H"
// Butterfly-Next, 2026-12-31. Derived from Foundation 13
// multicomponentFluid/thermophysicalPredictor.C. The near-uniform, source-free
// binary case solves Y - Yref. Energy and thermodynamics use the original Y.
// The only transient application is an explicitly selected closed, unfiltered
// recirculation loop with uniform initial composition and no species source.
namespace Foam { namespace solvers {
class bfCarbonflySteady : public multicomponentFluid
{
    volScalarField excess_;
public:
    TypeName("bfCarbonflySteady");
    bfCarbonflySteady(fvMesh& m)
    : multicomponentFluid(m),
      excess_(IOobject("CO2Excess",m.time().name(),m,IOobject::MUST_READ,IOobject::AUTO_WRITE),m)
    {
        const bool uniformLoop =
            m.time().controlDict().lookupOrDefault<Switch>("cfUniformRecirculation", false);
        if (m.schemes().steady() == uniformLoop || Y.size() != 2)
        {
            FatalErrorInFunction
                << "Expected a steady binary mixture or a transient "
                << "cfUniformRecirculation case" << exit(FatalError);
        }
    }
    void thermophysicalPredictor() override;
};
defineTypeNameAndDebug(bfCarbonflySteady,0);
addToRunTimeSelectionTable(solver, bfCarbonflySteady, fvMesh);
}}
void Foam::solvers::bfCarbonflySteady::thermophysicalPredictor()
{
    tmp<fv::convectionScheme<scalar>> mvConvection
    (
        fv::convectionScheme<scalar>::New
        (
            mesh,
            fields,
            phi,
            mesh.schemes().div("div(phi,Yi_h)")
        )
    );

    reaction->correct();

    forAll(Y, i)
    {
        volScalarField& Yi = Y_[i];

        if (thermo_.solveSpecie(i))
        {
            if (Yi.name() != "CO2" || fvModels().addsSupToField(Yi.name()))
            {
                FatalErrorInFunction << "Expected source-free CO2 transport" << exit(FatalError);
            }
            const scalar Yref = mesh.time().controlDict().lookup<scalar>("cfReferenceY");
            // Shifting drops Yref*(ddt(rho) + div(phi)). Check the unshifted
            // matrix independently before relaxation, including continuity error.
            fvScalarMatrix unshifted
            (
                fvm::ddt(rho,Yi) + mvConvection->fvmDiv(phi,Yi) + thermophysicalTransport->divj(Yi)
            );
            scalar massScale = 0;
            forAll(phi.boundaryField(), b)
            {
                if (!phi.boundaryField()[b].coupled())
                    massScale += Yref*sum(max(-phi.boundaryField()[b],scalar(0)));
            }
            reduce(massScale, sumOp<scalar>());
            massScale = max(massScale,scalar(1e-30));
            Info << "CO2 physical L1 defect / supply = "
                 << gSum(mag(unshifted.residual()()))/massScale << endl;
            fvScalarMatrix qEqn
            (
                fvm::ddt(rho,excess_) + fvm::div(phi,excess_) + thermophysicalTransport->divj(excess_)
            );
            qEqn.relax();
            qEqn.solve();
            Yi.primitiveFieldRef() = excess_.primitiveField() + Yref;
            Yi.correctBoundaryConditions();

        }
        else
        {
            Yi.correctBoundaryConditions();
        }
    }

    thermo_.normaliseY();


    volScalarField& he = thermo_.he();

    fvScalarMatrix EEqn
    (
        fvm::ddt(rho, he) + mvConvection->fvmDiv(phi, he)
      + fvc::ddt(rho, K) + fvc::div(phi, K)
      + pressureWork
        (
            he.name() == "e"
          ? mvConvection->fvcDiv(phi, p/rho)()
          : -dpdt
        )
      + thermophysicalTransport->divq(he)
     ==
        reaction->Qdot()
      + (
            buoyancy.valid()
          ? fvModels().source(rho, he) + rho*(U & buoyancy->g)
          : fvModels().source(rho, he)
        )
    );

    EEqn.relax();

    fvConstraints().constrain(EEqn);

    EEqn.solve();

    fvConstraints().constrain(he);

    thermo_.correct();
}


// ************************************************************************* //
