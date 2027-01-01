/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "urbanMicroclimate.H"
#include "../../common/humidityDatum.H"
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

    humidityDatum datum(w_);
    auto transport = [&](volScalarField& x)
    {
        tmp<fvScalarMatrix> eqn
        (
            fvm::ddt(rho, x)
          + fvm::div(phi, x)
          - fvm::laplacian(rho*Dm + rho*momentumTransport->nut()/Sct, x)
         ==
            fvModels().source(rho, x)
        );
        grassCover_.addMoistureSup(eqn.ref());
        vegetation_.addMoistureSup(eqn.ref());
        return eqn;
    };

    if (datum.active()) datum.balance(transport(w_)(), phi);
    fvScalarMatrix wEqn(transport(datum.field()));
    wEqn.relax();

    fvConstraints().constrain(wEqn);

    wEqn.solve();

    datum.restore();
    fvConstraints().constrain(w_);

    waterSurface_.correctMoisture(w_);
}


// ************************************************************************* //
