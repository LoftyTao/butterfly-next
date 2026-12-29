/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "urbanMicroclimate.H"
#include "fvmDdt.H"
#include "fvmDiv.H"
#include "fvmLaplacian.H"

void Foam::solvers::urbanMicroclimate::moisturePredictor()
{
    waterSurface_.correctMoisture(w_);

    dimensionedScalar Dm
    (
        "Dm",
        dimensionSet(0, 2, -1, 0, 0, 0, 0),
        scalar(2.5e-5)
    );
    const scalar Sct = 0.7;

    fvScalarMatrix wEqn
    (
        fvm::ddt(rho, w_)
      + fvm::div(phi, w_)
      - fvm::laplacian(rho*Dm + rho*momentumTransport->nut()/Sct, w_)
     ==
        fvModels().source(rho, w_)
    );

    grassCover_.addMoistureSup(wEqn);
    vegetation_.addMoistureSup(wEqn);

    wEqn.relax();

    fvConstraints().constrain(wEqn);

    wEqn.solve();

    fvConstraints().constrain(w_);

    waterSurface_.correctMoisture(w_);
}


// ************************************************************************* //
