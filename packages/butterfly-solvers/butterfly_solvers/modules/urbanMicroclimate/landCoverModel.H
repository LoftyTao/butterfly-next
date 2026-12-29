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
    Foam::solvers::landCoverModel

Description
    Runtime land-cover metadata validation for Butterfly urban microclimate
    cases.

SourceFiles
    landCoverModel.C

\*---------------------------------------------------------------------------*/

#ifndef landCoverModel_H
#define landCoverModel_H

#include "IOdictionary.H"
#include "fvMesh.H"

namespace Foam
{
namespace solvers
{

class landCoverModel
{
    // Private Data

        //- Mesh that owns the land-cover patches
        const fvMesh& mesh_;


    // Private Member Functions

        //- Read one metadata model dictionary and validate patch references
        void readModel
        (
            const word& dictName,
            const word& modelEntryName
        ) const;

        //- Count and validate feature patch mappings
        label countPatchMappings
        (
            const dictionary& featuresDict,
            const word& dictName
        ) const;


public:

    // Constructors

        //- Construct from mesh and land-cover property dictionaries
        landCoverModel(const fvMesh& mesh);

        //- Disallow default bitwise copy construction
        landCoverModel(const landCoverModel&) = delete;


    //- Destructor
    ~landCoverModel();


    // Member Operators

        //- Disallow default bitwise assignment
        void operator=(const landCoverModel&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
