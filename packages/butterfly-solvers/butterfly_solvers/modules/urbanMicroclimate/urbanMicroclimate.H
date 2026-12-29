/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of Butterfly Solver.

    Butterfly Solver is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by the Free
    Software Foundation, either version 3 of the License, or (at your option)
    any later version.

Class
    Foam::solvers::urbanMicroclimate

Description
    OpenFOAM v13 foamRun solver module for Butterfly outdoor microclimate cases.

SourceFiles
    urbanMicroclimate.C

\*---------------------------------------------------------------------------*/

#ifndef urbanMicroclimate_H
#define urbanMicroclimate_H

#include "fluid.H"
#include "grassCoverSourceModel.H"
#include "landCoverModel.H"
#include "solarLoadMapModel.H"
#include "vegetationSourceModel.H"
#include "waterSurfaceModel.H"

namespace Foam
{
namespace solvers
{

class urbanMicroclimate
:
    public fluid
{
    // Private Data

        //- Specific humidity transport field
        volScalarField w_;

        //- Runtime water surface controls
        waterSurfaceModel waterSurface_;

        //- Runtime land-cover metadata validation
        landCoverModel landCover_;

        //- Runtime solar-load map metadata validation
        solarLoadMapModel solarLoadMap_;

        //- Runtime vegetation drag, heat, and moisture source terms
        vegetationSourceModel vegetation_;

        //- Runtime grass-cover heat and moisture source terms
        grassCoverSourceModel grassCover_;


    // Private Member Functions

        //- Solve the UMCF water-vapour transport equation
        void moisturePredictor();


public:

    TypeName("urbanMicroclimate");

    urbanMicroclimate(fvMesh& mesh);

    urbanMicroclimate(const urbanMicroclimate&) = delete;

    virtual ~urbanMicroclimate();

    virtual void momentumPredictor();

    virtual void thermophysicalPredictor();

    void operator=(const urbanMicroclimate&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
