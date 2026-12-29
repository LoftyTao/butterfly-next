/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "urbanMicroclimate.H"
#include "fvcDdt.H"
#include "fvmDiv.H"

void Foam::solvers::urbanMicroclimate::thermophysicalPredictor()
{
    waterSurface_.correct(thermo_.T(), solarLoadMap_);
    vegetation_.correct(thermo_.T(), w_, U, solarLoadMap_);
    grassCover_.correct(thermo_.T(), w_, U, solarLoadMap_);

    volScalarField& he = thermo_.he();

    fvScalarMatrix EEqn
    (
        fvm::ddt(rho, he) + fvm::div(phi, he)
      + fvc::ddt(rho, K) + fvc::div(phi, K)
      + pressureWork
        (
            he.name() == "e"
          ? fvc::div(phi, p/rho)()
          : -dpdt
        )
      + thermophysicalTransport->divq(he)
     ==
        (
            buoyancy.valid()
          ? fvModels().source(rho, he) + rho*(U & buoyancy->g)
          : fvModels().source(rho, he)
        )
    );

    solarLoadMap_.addSup(EEqn);
    vegetation_.addEnergySup(EEqn);
    grassCover_.addEnergySup(EEqn);

    EEqn.relax();

    fvConstraints().constrain(EEqn);

    EEqn.solve();

    fvConstraints().constrain(he);

    thermo_.correct();

    waterSurface_.correct(thermo_.T(), solarLoadMap_);
    moisturePredictor();
}


// ************************************************************************* //
