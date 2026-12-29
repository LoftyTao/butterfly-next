/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "urbanMicroclimate.H"
#include "addToRunTimeSelectionTable.H"

namespace Foam
{
namespace solvers
{
    defineTypeNameAndDebug(urbanMicroclimate, 0);
    addToRunTimeSelectionTable(solver, urbanMicroclimate, fvMesh);
}
}

Foam::solvers::urbanMicroclimate::urbanMicroclimate(fvMesh& mesh)
:
    fluid(mesh),
    w_
    (
        IOobject
        (
            "w",
            mesh.time().name(),
            mesh,
            IOobject::MUST_READ,
            IOobject::AUTO_WRITE
        ),
        mesh
    ),
    waterSurface_(mesh),
    landCover_(mesh),
    solarLoadMap_(mesh),
    vegetation_(mesh),
    grassCover_(mesh)
{}


Foam::solvers::urbanMicroclimate::~urbanMicroclimate()
{}


// ************************************************************************* //
